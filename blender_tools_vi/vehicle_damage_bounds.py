"""Body deformation bounds for authored boxes.

The scalar field is provisional. We sample the minimum signed box distance
in metres, negative inside. The game interpretation and the use of rigid
boxes for the main body have not been verified in game. Passive panel cells
reference no distance samples and carry one empty auxiliary record per region.
"""

import math
import struct

import numpy as np

from .vehicle_rig import quat
from .vehicle_writer import alloc, link, require, table

_FIELDS = (0x50, 0x80, 0x90, 0xA0, 0xB0, 0xC0, 0xE0, 0x128)
_HEADER = struct.Struct("<4f4I4f4f3fIII")


def _mapping(chassis):
    """Keep the original group/child indices separate from compact map rows."""
    groups, boxes = bytearray(), bytearray()
    lookup = np.full(len(chassis.shapes), 0xFFFF, dtype="<u2")
    child = 0
    for physical, (name, shapes) in enumerate(chassis.groups.items()):
        group, begin = len(groups) // 12, len(boxes) // 48
        bone = chassis.ids[name]
        for shape in shapes:
            if name in ("chassis", "bodyshell") and shape.kind == 3:
                local = np.linalg.inv(chassis.joints[bone].world) @ shape.world
                lookup[child] = len(boxes) // 48
                boxes.extend(
                    struct.pack("<3fHH4f3fI", *local[:3, 3], child, group, *quat(local), *shape.half, 6)
                )
            child += 1
        count = len(boxes) // 48 - begin
        if count:
            groups.extend(struct.pack("<6H", 3, physical, bone, 0, count, begin))
    require(len(boxes) > 0, "Damage bounds require a chassis or bodyshell box")
    return groups, boxes, lookup.tobytes()


def _axes(nodes, cells):
    xyz = np.asarray(nodes, dtype="<f4")
    indices = np.asarray(cells)
    require(
        xyz.ndim == 2 and xyz.shape[1] == 3 and 8 <= len(xyz) <= 65535 and np.isfinite(xyz).all(),
        "Invalid damage nodes",
    )
    x, y, z = (np.unique(col) for col in xyz.T)
    x = x[::-1]
    require(
        min(len(x), len(y), len(z)) >= 2 and len(x) * len(y) * len(z) == len(xyz), "Incomplete damage lattice"
    )
    grid = np.arange(len(xyz)).reshape(len(y), len(x), len(z))
    require(
        np.all(xyz[grid, 0] == x[None, :, None])
        and np.all(xyz[grid, 1] == y[:, None, None])
        and np.all(xyz[grid, 2] == z),
        "Invalid damage node order",
    )
    expected = grid[:-1, :-1, :-1].reshape(-1, 1) + grid[:2, :2, :2].ravel()
    require(indices.dtype.kind in "iu" and np.array_equal(indices, expected), "Invalid damage cells")

    # Refine each interval into thirds. Adjacent cells share a single sample
    # at their common endpoint, even for non-uniform node spacing.
    def refine(axis):
        return np.interp(np.arange(3 * len(axis) - 2), 3 * np.arange(len(axis)), axis)

    return refine(y), refine(x), refine(z)


def _samples(nodes, cells, chassis):
    y, x, z = _axes(nodes, cells)
    shape = (len(y), len(x), len(z))
    out = np.empty(math.prod(shape), dtype="<f4")
    boxes = [c for c in chassis.shapes if c.kind == 3]
    for start in range(0, len(out), 32768):
        chunk = out[start : start + 32768]
        iy, ix, iz = np.unravel_index(np.arange(start, start + len(chunk)), shape)
        points = np.column_stack((x[ix], y[iy], z[iz]))
        chunk.fill(np.inf)
        for box in boxes:
            local = (points - box.world[:3, 3]) @ box.world[:3, :3]
            d = np.abs(local) - box.half
            outside = np.linalg.norm(np.maximum(d, 0), axis=1)
            distance = outside + np.minimum(d.max(axis=1), 0)
            np.minimum(chunk, distance, out=chunk)
    require(np.isfinite(out).all(), "Invalid damage distance samples")
    windows = np.lib.stride_tricks.sliding_window_view(out.reshape(shape), (4, 4, 4))
    return windows[::3, ::3, ::3].reshape(-1, 64)


def _header(samples):
    return _HEADER.pack(
        1,
        1,
        1,
        1,
        4,
        4,
        4,
        16,
        1 / 3,
        1 / 3,
        1 / 3,
        0,
        3,
        3,
        3,
        0,
        math.sqrt(1 / 3),
        samples.min(),
        samples.max(),
        64,
        27,
        0,
    )


def _field_ids(count, regions):
    total = sum(row[4] for row in regions) if regions else count
    fields = np.full(total, 65535, dtype="<u2")
    fields[:count] = np.arange(count, dtype="<u2")
    return fields


def write(v, q, nodes, cells, chassis, regions=None):
    """Append mapped rigid bounds and one 4×4×4 scalar field per cell."""
    require(
        0 <= q <= len(v) - 0x138 and all(not any(v[q + k : q + k + 16]) for k in _FIELDS),
        "Expected empty damage bound slots",
    )
    groups, boxes, lookup = _mapping(chassis)
    samples = _samples(nodes, cells, chassis)
    n = len(samples)
    fields = _field_ids(n, regions)
    table(v, q + 0x50, fields.tobytes(), len(fields))
    table(v, q + 0x80, groups, len(groups) // 12)
    table(v, q + 0x90, boxes, len(boxes) // 48)
    # +A0/+B0 are trilinear vertex maps for triangle bounds, absent here.
    table(v, q + 0xC0, lookup, len(chassis.shapes))
    table(v, q + 0xE0, 112 * n, n)
    base = len(v) - 112 * n
    data = alloc(v, samples.tobytes())
    for i, row in enumerate(samples):
        at = base + 112 * i
        v[at : at + 88] = _header(row)
        link(v, at + 88, data + 256 * i)
        struct.pack_into("<II", v, at + 96, 64, 64)
    count = len(regions) if regions else 1
    table(v, q + 0x128, 120 * count, count)


def verify(r, q, nodes, cells, chassis, regions=None):
    """Check all authored links, including samples, ranges and omitted maps."""
    require(0 <= q <= r.end - 0x138, "Truncated damage header")
    spans = []

    def read(offset, count, size):
        field = q + offset
        pos = r.ptr(field)
        end = pos + size * count
        require(
            r.u(field + 8) == count * 65537
            and not r.u(field + 12)
            and q + 0x138 <= pos
            and end <= r.end
            and pos % 16 == 0,
            "Invalid damage bound array",
        )
        spans.append((pos, end))
        return pos

    groups, boxes, lookup = _mapping(chassis)
    samples = _samples(nodes, cells, chassis)
    ids = _field_ids(len(samples), regions).tobytes()
    for off, stride, expected in (
        (0x50, 2, ids),
        (0x80, 12, groups),
        (0x90, 48, boxes),
        (0xC0, 2, lookup),
        (0x128, 120, bytes(120 * (len(regions) if regions else 1))),
    ):
        pos = read(off, len(expected) // stride, stride)
        require(r.data[pos : pos + len(expected)] == expected, "Damage bound mapping mismatch")
    require(not any(r.data[q + 0xA0 : q + 0xC0]), "Unexpected triangle deformation map")
    base = read(0xE0, len(samples), 112)
    for i, row in enumerate(samples):
        at = base + 112 * i
        pos = r.ptr(at + 88)
        require(
            r.data[at : at + 88] == _header(row)
            and r.u(at + 96) == r.u(at + 100) == 64
            and not r.u(at + 104, "Q")
            and pos >= q + 0x138
            and pos % 16 == 0
            and pos + 256 <= r.end
            and r.data[pos : pos + 256] == row.tobytes(),
            "Damage field sample or header mismatch",
        )
        spans.append((pos, pos + 256))
    spans.sort()
    require(all(a[1] <= b[0] for a, b in zip(spans, spans[1:])), "Overlapping damage arrays")

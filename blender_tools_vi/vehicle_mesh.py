"""Build rigid drawable lists from authored triangles, without a source resource.

Experimental readback layout. Channel declarations, buffer views and model flags
follow the measured rigid vehicle layout. Unidentified per-geometry data stays
zero. A successful readback does not establish runtime compatibility.
"""

import struct
import numpy as np

from . import meshlets, vehicle_writer as wr
from .geometry import Resource
from .vehicle_writer import alloc, bbox, link, pointers, require, table, union


def _vertices(attr, faces, bone, grid=None):
    n = len(attr)
    low, step, words, xyz = meshlets.quantized(attr[:, :3], faces)
    data = bytearray(128)
    struct.pack_into("<I3fI3ff", data, 92, 0x200, *low, 2, *step, 4.0)
    desc = bytearray(320)
    struct.pack_into("<52I", desc, 0, *([128] * 52))
    stride = 0

    def channel(k, values, fmt, tag):
        nonlocal stride
        width = values.nbytes // n
        off = alloc(data, values.tobytes(), 4)
        struct.pack_into("<I", desc, 4 * k, off)
        desc[208 + k], desc[260 + k] = width, fmt
        struct.pack_into("<I", data, 4 * wr.SLOTS.index(k), ((off // 2) << 8) | tag)
        stride += width

    # Each active stream has both a declaration format and a header tag.
    # Packed positions and deformation records use the same width as float2.
    channel(0, words, 16, 0x42)
    channel(4, wr.frame(attr, faces), 41, 0x21)
    x, y, z = np.rint((attr[:, 3:6] + 1) * 511.5).clip(0, 1023).astype("<u4").T
    channel(9, x | (y << 10) | (z << 20) | 0xC0000000, 24, 0x27)
    channel(20, np.full(n, bone, dtype="<u2"), 57, 0)
    for k in range(3):
        channel(24 + k, attr[:, 8 + 4 * k : 12 + 4 * k].astype("B"), 28, 0x26)
    uv = attr[:, 6:8]
    packed = np.rint(uv * 8192)
    if packed.min() < -32768 or packed.max() > 32767:
        channel(28, uv.astype("<f4"), 16, 0x42)
        packed = np.rint((uv - np.floor(uv)) * 8192)
    else:
        channel(28, packed.astype("<i2"), 38, 0x28)
    for k in (29, 30, 31):
        channel(k, packed.astype("<i2"), 38, 0x28)
    if grid is not None and grid.deforms(bone):
        channel(33, grid.bind(xyz, bone), 16, 0x42)
    else:
        channel(33, wr.rigid_deformation(xyz, bone), 16, 0x42)
    require(stride <= 255 and n <= 65535, "Vertex stream overflow")
    struct.pack_into("<Q", desc, 312, (n << 10) | (stride << 2) | 1)
    return data, desc, xyz


def _geometry(v, phy, attr, faces, spans, bone, size, grid=None):
    vertices, desc, xyz = _vertices(attr, faces, bone, grid)
    indices = meshlets.encode(xyz, spans, bone)
    struct.pack_into("<I", indices, 0, 0xC0020000 | len(spans))
    g, record = alloc(v, 80), alloc(v, 32)
    link(v, g + 64, record)
    struct.pack_into("<I", v, g + 44, size)
    refs = sum(len(ids) for ids, _ in spans)
    struct.pack_into("<HHI", v, record + 8, len(spans), len(faces), 0x80000080 | (refs << 8))
    for field, data, length in ((g + 8, vertices, 80), (record, indices, 64)):
        buf = alloc(v, length)
        link(v, field, buf)
        kind, flags = (9, 0x1601) if field == g + 8 else (8, 0x1380)
        struct.pack_into("<IHHI", v, buf + 8, len(data) // 4, 4, kind, flags)
        link(v, buf + 24, alloc(phy, data), wr.P)
        view = alloc(v, 32)
        link(v, buf + 40, view)
        struct.pack_into("<HHI", v, view + 16, 0x214, 0xFFFF, 0xFFFFFFFF)
        if field == g + 8:
            link(v, buf + 64, alloc(v, desc))
    return g, np.stack((xyz.min(0) - 0.001, xyz.max(0) + 0.001))


def _records(v, phy, groups, size, shader_count, grid=None):
    for (shader, bone), arrays in groups.items():
        require(0 <= shader < shader_count, "Shader outside the drawable shader group")
        require(0 <= bone < size, "Rigid bone outside the drawable skeleton")
        triangles = np.concatenate(arrays)
        require(
            triangles.shape[1:] == (3, 20) and len(triangles) and np.isfinite(triangles).all(),
            "Invalid triangle attributes",
        )
        a = np.ascontiguousarray(triangles, dtype=float).reshape(-1, 20)
        require(np.abs(a[:, :3]).max() <= 4, "Rigid deformation position outside +/-4 m")
        # Compare whole loops so seams and per-corner colour changes survive.
        _, first, inv = np.unique(a.view("V160").ravel(), return_index=True, return_inverse=True)
        faces = inv.reshape(-1, 3)
        repeated = np.flatnonzero(np.any(faces == np.roll(faces, 1, axis=1), axis=1))
        if len(repeated):
            faces[repeated] = len(first) + np.arange(3 * len(repeated)).reshape(-1, 3)
            first = np.r_[first, (3 * repeated[:, None] + np.arange(3)).ravel()]
        start = 0
        for ids, f, spans in meshlets.partition(faces):
            g, box = _geometry(v, phy, a[first[ids]], f, spans, bone, size, grid)
            yield g, box, shader, bone, start, len(f)
            start += len(f)
        require(start == len(faces), "Incomplete mesh partition")


def _model(v, rows, size):
    m = alloc(v, 64)
    n = len(rows)
    table(v, m + 8, pointers([row[0] for row in rows]), n)
    struct.pack_into("<I", v, m + 20, size)
    # Full count at +20. The low byte repeats at +48, adjacent to flags
    # whose low bit remains set even on skeletons smaller than 256 bones.
    struct.pack_into("<BB2xHH", v, m + 48, size & 255, 0x31, 0x1FF, n)
    boxes = [row[1] for row in rows]
    if n > 1:
        boxes.insert(0, union(boxes))
    link(v, m + 24, alloc(v, b"".join(map(bbox, boxes))))
    link(v, m + 32, alloc(v, struct.pack(f"<{n}H", *(row[2] for row in rows))))
    link(v, m + 40, alloc(v, wr.rigid_masks(size, [row[3] for row in rows])))
    return m


def verify_lod_ranges(r, lod_count):
    """Check each LOD's half-open range in the flattened model list."""
    draw = r.ptr(24)
    info = r.ptr(draw + 176)
    require(
        1 <= lod_count <= 2 and info + 48 <= r.end and r.u(info + 24) == lod_count * 65537,
        "Invalid LOD range count or capacity",
    )
    ranges = r.ptr(info + 16)
    require(ranges + 4 * lod_count <= r.end, "Truncated LOD ranges")
    start = 0
    for slot in range(lod_count):
        listing = r.ptr(draw + 80 + 8 * slot)
        require(listing + 16 <= r.end, "Truncated LOD model list")
        count = r.u(listing + 8, "H")
        stop = start + count
        require(
            count > 0 and struct.unpack_from("<HH", r.data, ranges + 4 * slot) == (start, stop),
            f"Wrong model range for LOD {slot}",
        )
        start = stop
    require(r.u(info + 40) == start * 65537, "LOD ranges do not cover the model table")


def draw_lists(v, phy, levels, chassis, grid=None):
    """Append model tables to a fresh drawable and return vehicle_writer.verify checks."""
    r = Resource(v, len(v))
    o = r.ptr(24)
    size = len(chassis.joints)
    require(0 < size <= 1024 and r.u(r.ptr(o + 24) + 108, "H") == size, "Invalid rig size")
    shader_count = r.u(r.ptr(o + 16) + 24, "H")
    require(1 <= len(levels) <= 2 and all(levels), "Expected one or two nonempty LODs")
    lod_ranges, ranges, checks, boxes = [], [], [], []
    for slot, groups in enumerate(levels):
        rows = list(_records(v, phy, groups, size, shader_count, grid))
        models = []
        first_model = len(ranges)
        for i in range(0, len(rows), 255):
            part = rows[i : i + 255]
            model = _model(v, part, size)
            v[model + 49] |= slot << 3
            models.append(model)
            ranges.append((len(checks), len(checks) + len(part)))
            for _, box, shader, bone, start, count in part:
                checks.append((slot, shader, bone, start, count))
                boxes.append(box)
        lod_ranges.append((first_model, len(ranges)))
        lst = alloc(v, 16)
        link(v, o + 80 + 8 * slot, lst)
        table(v, lst, pointers(models), len(models))
    n = len(checks)
    require(4 * n <= 65535, "Too many UV density records")
    # The five table descriptors occupy 80 bytes. The two trailing
    # optional descriptors must not alias the first UV values.
    at = alloc(v, 112)
    link(v, o + 176, at)
    # Unit density for four UV layers, then LOD -> model -> geometry -> box.
    table(v, at, struct.pack("<f", 1.0) * (4 * n), 4 * n)
    table(v, at + 16, b"".join(struct.pack("<HH", *pair) for pair in lod_ranges), len(lod_ranges))
    table(v, at + 32, b"".join(struct.pack("<HH", *pair) for pair in ranges), len(ranges))
    table(v, at + 48, b"".join(struct.pack("<HH", i, i + 1) for i in range(n)), n)
    basis = struct.pack("<12f", 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0)
    table(v, at + 64, b"".join(bbox(box) + basis for box in boxes), n)
    bounds = union(boxes)
    v[o + 48 : o + 80] = bbox(bounds)
    for field, box in ((o + 32, bounds), (128, union([bounds, chassis.box]))):
        centre = box.mean(0)
        struct.pack_into("<4f", v, field, *centre, np.linalg.norm(box[1] - centre))
    verify_lod_ranges(Resource(v, len(v)), len(levels))
    return checks

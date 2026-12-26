"""Offline single-body hexahedral solver data for an orthogonal grid.

Only the root array at deformation +0xF0 is owned here. Node W is reciprocal
mass. The authored total is distributed equally, independent of resolution.
Material coefficients are an experimental uniform tuning. Neither that tuning
nor the relationship to the rigid body mass has been validated in game.
"""

import math
import struct

import numpy as np

from .vehicle_writer import require, table

ROOT = 360
# Value shared by all measured three-dimensional pickup roots in 1.0.2.1.
# Auxiliary sheet solvers also use other values and are not written here.
ROOT_LAYOUT = 0x59
# Cell fields following rest volume. These are adjustable solver parameters,
# independent of the model geometry, in their on-disk order.
RESTRAINT = (15135417.0, 0.00765625, 1.0, 0.01, 2.0, 10000.0)
BEND = 2.0e-11
CELL = np.dtype([("corners", "<u2", 8), ("volume", "<f4"), ("solver", "<f4", 6)])
HINGE = np.dtype([("pairs", "<u2", 6), ("solver", "<f4", 7)])


def _grid(nodes, cells, mass):
    xyz = np.asarray(nodes, dtype="<f4")
    indices = np.asarray(cells)
    require(
        xyz.ndim == 2 and xyz.shape[1] == 3 and 8 <= len(xyz) <= 65535 and np.isfinite(xyz).all(),
        "Invalid lattice points",
    )
    require(
        indices.ndim == 2
        and indices.shape[1] == 8
        and 1 <= len(indices) <= 65535
        and indices.dtype.kind in "iu"
        and indices.min() >= 0
        and indices.max() < len(xyz),
        "Invalid lattice indices",
    )
    require(
        math.isfinite(mass) and 0 < mass <= np.finfo("f").max and len(xyz) / mass <= np.finfo("f").max,
        "Invalid lattice mass",
    )
    x, y, z = (np.unique(col) for col in xyz.T)
    x = x[::-1]
    require(
        min(len(x), len(y), len(z)) >= 2 and len(x) * len(y) * len(z) == len(xyz),
        "Incomplete lattice or zero volume",
    )
    grid = np.arange(len(xyz)).reshape(len(y), len(x), len(z))
    require(
        np.all(xyz[grid, 0] == x[None, :, None])
        and np.all(xyz[grid, 1] == y[:, None, None])
        and np.all(xyz[grid, 2] == z),
        "Unexpected lattice point order",
    )
    # Corner bits 0,1,2 advance along +Z, -X, +Y respectively.
    origins = grid[:-1, :-1, :-1].ravel()
    offsets = grid[:2, :2, :2].ravel()
    require(np.array_equal(indices, origins[:, None] + offsets), "Invalid lattice connectivity")
    count = (len(x) - 2) * (len(y) - 1) + (len(y) - 2) * (len(x) - 1)
    require(count <= 65535, "Too many lattice hinges")
    return xyz, indices, grid[:, :, 0], count


def _edges(floor):
    # Two parallel pairs on either side of the common edge. Walk by cell
    # rather than emitting both directions of each internal floor edge.
    ny, nx = floor.shape
    for y in range(ny - 1):
        for x in range(nx - 1):
            if x + 2 < nx:
                yield floor[y : y + 2, x : x + 3][::-1].T.ravel()
            if y + 2 < ny:
                yield floor[y : y + 3, x : x + 2].ravel()


def write(v, q, nodes, cells, mass):
    """Append one independent body. q is the deformation header address."""
    require(0 <= q <= len(v) - 256 and not any(v[q + 240 : q + 256]), "Expected empty lattice slot")
    xyz, indices, floor, count = _grid(nodes, cells, mass)
    points = np.empty((len(xyz), 4), dtype="<f4")
    points[:, :3] = xyz
    points[:, 3] = len(xyz) / mass
    boxes = np.empty(len(indices), dtype=CELL)
    boxes["corners"] = indices
    # For axis-aligned bricks the six rest tetrahedra sum to the box volume.
    spans = xyz[indices[:, 7]].astype(float) - xyz[indices[:, 0]]
    boxes["volume"] = -np.prod(spans, axis=1)
    boxes["solver"] = RESTRAINT
    require(np.all(np.isfinite(boxes["volume"]) & (boxes["volume"] > 0)), "Invalid cell volume")
    hinges = np.empty(count, dtype=HINGE)
    for i, ids in enumerate(_edges(floor)):
        a, _, c, d, e, _ = xyz[ids].astype(float)
        # Planar rest angle is zero. Average span is half the distance
        # between the outer edges. Compliance scales inversely with edge length.
        hinges[i] = (ids, (2 / np.linalg.norm(e - a), 0, BEND / np.linalg.norm(c - d), 0, 0, 1, 0))
    require(np.isfinite(hinges["solver"]).all(), "Invalid lattice hinge")
    table(v, q + 240, ROOT, 1)
    b = len(v) - ROOT
    table(v, b, points.tobytes(), len(points))
    table(v, b + 80, boxes.tobytes(), len(boxes))
    if count:
        table(v, b + 128, hinges.tobytes(), count)
    # Presence is stored separately from the pointer and count. A nonempty
    # array with this byte cleared is inconsistent with the native layout.
    v[b + 251] = int(bool(count))
    struct.pack_into("<3f", v, b + 196, 1.0e-6, 1.0e6, 1.0)
    struct.pack_into("<f", v, b + 280, mass)
    v[b + 352 : b + 357] = b"\xff" * 5  # No parent or attachment indices.
    struct.pack_into("<H", v, b + 358, ROOT_LAYOUT)


def verify(r, q, nodes, cells, mass):
    """Check links, rest geometry and solver coefficients in the virtual section."""
    xyz, indices, floor, count = _grid(nodes, cells, mass)
    require(0 <= q <= r.end - 256, "Invalid lattice header")
    spans = [(q, q + 256)]

    def read(field, n, stride):
        require(
            r.u(field + 8) == n | (n << 16) and r.u(field + 12) == 0,
            "Invalid lattice count or capacity",
        )
        pos = r.ptr(field)
        end = pos + n * stride
        require(
            pos % 16 == 0 and end <= r.end and all(end <= lo or pos >= hi for lo, hi in spans),
            "Invalid or overlapping lattice array",
        )
        spans.append((pos, end))
        return pos

    b = read(q + 240, 1, ROOT)
    require(r.u(b + 251, "B") == int(bool(count)), "Incorrect lattice hinge flag")
    require(r.u(b + 358, "H") == ROOT_LAYOUT, "Invalid lattice root layout")
    # This writer never emits auxiliary soft bodies or attachment arrays.
    for lo, hi in ((16, 80), (96, 128), (144, 192), (288, 352)):
        require(not any(r.data[b + lo : b + hi]), "Unexpected auxiliary lattice array")
    start = read(b, len(xyz), 16)
    points = r.array(start, "<f4", len(xyz) * 4).reshape(-1, 4)
    require(
        np.array_equal(points[:, :3], xyz)
        and np.all(points[:, 3] == np.float32(len(xyz) / mass))
        and r.u(b + 280, "f") == np.float32(mass),
        "Invalid lattice point or mass",
    )
    require(
        np.array_equal(r.array(b + 196, "<f4", 3), np.array([1.0e-6, 1.0e6, 1.0], "f"))
        and r.data[b + 352 : b + 357] == b"\xff" * 5,
        "Invalid solver root",
    )
    records = r.array(read(b + 80, len(indices), 44), CELL, len(indices))
    require(np.array_equal(records["corners"], indices), "Invalid cell references")
    corners = xyz[indices].astype(float)
    volume = np.prod(np.ptp(corners, axis=1), axis=1)
    require(
        np.all(records["volume"] > 0)
        and np.array_equal(records["volume"], volume.astype("f"))
        and np.all(records["solver"] == np.array(RESTRAINT, "f")),
        "Invalid cell restraints",
    )
    if not count:
        require(not any(r.data[b + 128 : b + 144]), "Unexpected lattice hinges")
        return
    hinges = r.array(read(b + 128, count, 40), HINGE, count)
    for entry, ids in zip(hinges, _edges(floor), strict=True):
        require(np.array_equal(entry["pairs"], ids), "Invalid lattice hinge references")
        a, _, c, d, e, _ = xyz[ids].astype(float)
        length = np.linalg.norm(c - d)
        area = np.linalg.norm(np.cross(c - d, e - a))
        target = np.array([2 * length / area, 0, BEND / length, 0, 0, 1, 0], "f")
        require(np.array_equal(entry["solver"], target), "Invalid lattice hinge parameters")

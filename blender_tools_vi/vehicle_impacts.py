"""Six local impact regions for the experimental authored deformation cage.

The zone layout and array types follow the measured resource schema. Stage
positions and the response curve are computed from our own regular cells.
They describe offline compression, not the game's engine damage calculation.
"""

import struct

import numpy as np

from .vehicle_writer import alloc, link, require


def _wide(points):
    return np.asarray(points, dtype="<f4")[..., [0, 1, 2, 0]]


def _tables(nodes, cells):
    # Compress only the outer skins toward the next node layer. Pin the floor
    # vertically and leave all interior layers fixed, even at the last stage.
    xyz = nodes.astype(float)
    low, high = xyz.min(0), xyz.max(0)
    pitch = np.ptp(xyz[cells[0]], axis=0)
    delta = ((xyz == low).astype(float) - (xyz == high)) * pitch
    delta[xyz[:, 2] == low[2], 2] = 0
    depths = np.array([0.04, 0.17, 0.35, 0.71])[:, None, None]
    stages = xyz + depths * delta
    volumes = np.prod(np.ptp(stages[:, cells], axis=2), axis=2)
    require(np.all(volumes > 0), "Collapsed impact cell")
    width = (high - low) / [2, 3, 1]
    # Assign boundaries using integer lattice coordinates. Float32 rounding
    # at both one-third planes can otherwise leave only one middle node row.
    indices = np.rint((xyz - low) / pitch).astype(int)
    ix, iy = np.minimum(indices * [2, 3, 0] // indices.max(0), [1, 2, 0]).T[:2]
    owner = iy * 2 + ix
    boxes, regions = [], []
    for zone in range(6):
        x, y = zone % 2, zone // 2
        corner = low + width * [x, y, 0]
        bounds = _wide([corner, corner + width])
        bounds[:, 3] = [low[0], low[0] + width[0]]
        boxes.append(bounds)
        members = owner == zone
        inside = members[cells].all(axis=1)
        require(inside.any(), "Impact region has no complete cells")
        # Use the actual volume loss of the complete cells in this region.
        initial = np.prod(np.ptp(xyz[cells[inside]], axis=1), axis=1).sum()
        curve = np.r_[0, 1 - volumes[:, inside].sum(axis=1) / initial].astype("<f4")
        require(np.all(np.diff(curve) > 0) and curve[-1] < 1, "Invalid impact curve")
        steps = np.array([0.0, 0.25, 0.625, 1.0])
        dx, dy = np.meshgrid(steps * width[0] * (1 - 2 * x) * 0.1, steps * width[1] * (1 - y) * 0.2)
        offsets = _wide(np.column_stack([dx.ravel(), dy.ravel(), np.zeros(16)]))
        regions.append(
            (
                curve,
                offsets,
                np.flatnonzero(members).astype("<u2"),
                np.flatnonzero(members[cells].any(axis=1)).astype("<u2"),
            )
        )
    return _wide([low, high]), np.stack(boxes), regions, _wide(stages)


def write(v, q, nodes, cells):
    bounds, boxes, zones, positions = _tables(nodes, cells)
    root = alloc(v, 128)
    link(v, q + 256, root)
    v[root : root + 32] = bounds.tobytes()

    def put(at, data, count):
        struct.pack_into("<II", v, at, count, count)
        link(v, at + 8, alloc(v, data))

    put(root + 32, boxes.tobytes(), 6)
    put(root + 48, 6 * 64, 6)
    rows = len(v) - 6 * 64
    for i, zone in enumerate(zones):
        for j, data in enumerate(zone):
            put(rows + 64 * i + 16 * j, data.tobytes(), len(data))
    for i, layer in enumerate(positions):
        put(root + 64 + 16 * i, layer.tobytes(), len(layer))
    # Keep the optional tuning block neutral until its three scalars have
    # known authoring semantics. Never inherit values from another vehicle.
    link(v, q + 264, alloc(v, 512))


def verify(r, q, nodes, cells):
    bounds, boxes, zones, positions = _tables(nodes, cells)
    root = r.ptr(q + 256)
    require(root + 128 <= r.end and r.data[root : root + 32] == bounds.tobytes(), "Invalid impact bounds")
    tune = r.ptr(q + 264)
    require(tune + 512 <= r.end and not any(r.data[tune : tune + 512]), "Invalid impact tuning")

    def get(at, count, data):
        pos = r.ptr(at + 8)
        require(
            r.u(at) == r.u(at + 4) == count
            and pos % 16 == 0
            and pos + len(data) <= r.end
            and r.data[pos : pos + len(data)] == data,
            "Invalid impact region table",
        )

    get(root + 32, 6, boxes.tobytes())
    rows = r.ptr(root + 56)
    require(r.u(root + 48) == r.u(root + 52) == 6 and rows + 384 <= r.end, "Invalid impact zones")
    for i, zone in enumerate(zones):
        for j, data in enumerate(zone):
            get(rows + i * 64 + j * 16, len(data), data.tobytes())
    for i, layer in enumerate(positions):
        get(root + 64 + 16 * i, len(layer), layer.tobytes())

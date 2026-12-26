"""Native type-4 collision geometry for rigid, box-shaped doors and panes."""

import struct

import numpy as np

from .vehicle_triangles import encode_cuboid, verify_cuboid
from .vehicle_writer import alloc, check_span, link, pointers, require


SIZE = 304
PAD = .001


def margin(half):
    narrow = min(half) + PAD
    return .04 if narrow >= .06 else .5 * min(.04, narrow)


def _coordinates(half, inset):
    half = np.asarray(half, dtype=float)
    step = np.asarray((half + PAD) / 32767, dtype="<f4")
    signs = np.where(np.arange(8)[:, None] & (1 << np.arange(3)), 1., -1.)

    def pack(points):
        # Native signed packing adds half a step before truncation on both sides.
        raw = np.trunc(signs * points / step + .5)
        require(np.all(np.abs(raw) <= 32767) and np.all(raw * signs > 0),
                "Unrepresentable triangulated collision box")
        return raw.astype("<i2").tobytes()

    basis = struct.pack("<8f", *step, inset / 65534, 0, 0, 0, inset / 2)
    return basis, pack(half), pack(half - inset)


def write(v, b, half, inset, surface):
    basis, outer, inner = _coordinates(half, inset)
    polygons, incidence = encode_cuboid()
    link(v, b + 120, alloc(v, inner))
    struct.pack_into("<I", v, b + 132, 8)
    link(v, b + 136, alloc(v, polygons))
    v[b + 144:b + 176] = basis
    link(v, b + 176, alloc(v, outer))

    # One support vertex per octant. A set octant bit selects the negative
    # extreme, the inverse of our corner numbering. Keep this one allocation.
    octants = alloc(v, 128)
    link(v, b + 192, octants)
    link(v, b + 200, octants + 32)
    struct.pack_into("<8I", v, octants, *([1] * 8))
    v[octants + 32:octants + 96] = pointers(range(octants + 96, octants + 128, 4))
    struct.pack_into("<8I", v, octants + 96, *reversed(range(8)))

    struct.pack_into("<III", v, b + 208, 8, 12, 0x10100)
    link(v, b + 240, alloc(v, struct.pack("<II", surface, 0)))
    struct.pack_into("<I", v, b + 256, 4)
    owner = alloc(v, 48)
    link(v, b + 264, owner)
    struct.pack_into("<II", v, owner + 16, 8, 8)
    link(v, owner + 24, alloc(v, incidence))
    struct.pack_into("<I", v, b + 272, 0x20000)
    link(v, b + 280, alloc(v, 12))  # All twelve faces use material slot zero.
    struct.pack_into("<I", v, b + 288, 1)


def material(r, b):
    """Resolve the single contact shared by all faces of an authored cuboid."""
    check_span(r.end, b, SIZE)
    require(r.u(b + 16, "H") == 0x4304 and r.u(b + 288) == 1 and r.u(b + 212) == 12,
            "Invalid triangulated box material table")
    table, slots = r.ptr(b + 240), r.ptr(b + 280)
    check_span(r.end, table, 8)
    check_span(r.end, slots, 12)
    require(not any(r.data[slots:slots + 12]) and r.u(table + 4) == 0,
            "Invalid triangulated box surface slot")
    return r.u(table)


def verify(r, b, half, inset):
    check_span(r.end, b, SIZE)
    spans = [(b, b + SIZE)]

    def section(field, size):
        at = r.ptr(field)
        check_span(r.end, at, size)
        require(at % 16 == 0 and all(at + size <= lo or at >= hi for lo, hi in spans),
                "Misaligned or overlapping triangulated collision data")
        spans.append((at, at + size))
        return at

    require(r.u(b + 60) == 2 and not any(r.data[b + 64:b + 96])
            and r.u(b + 132) == r.u(b + 208) == 8 and r.u(b + 212) == 12
            and r.u(b + 216) == 0x10100 and r.u(b + 256) == 4 and r.u(b + 272) == 0x20000
            and all(r.u(b + k, "Q") == 0 for k in (112, 184, 248)),
            "Invalid triangulated collision header")
    basis, outer, inner = _coordinates(half, inset)
    require(r.data[b + 144:b + 176] == basis, "Incorrect cuboid quantization")
    for pos, expected in ((120, inner), (176, outer)):
        at = section(b + pos, 48)
        require(r.data[at:at + 48] == expected, "Incorrect cuboid vertices")
    octants = section(b + 192, 128)
    require(r.ptr(b + 200) == octants + 32, "Invalid cuboid octant table")
    for i in range(8):
        pos = octants + 96 + 4 * i
        require(r.u(octants + 4 * i) == 1 and r.ptr(octants + 32 + 8 * i) == pos and r.u(pos) == 7 - i,
                "Invalid cuboid support vertex")
    section(b + 240, 8)
    section(b + 280, 12)
    faces = section(b + 136, 192)
    owner = section(b + 264, 48)
    require(r.u(owner + 16) == r.u(owner + 20) == 8, "Invalid cuboid incidence count")
    last = section(owner + 24, 16)
    verify_cuboid(r.data[faces:faces + 192], r.data[last:last + 16])

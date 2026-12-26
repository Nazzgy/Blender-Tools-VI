"""Construct the virtual part of an authored single-drawable vehicle fragment.

The renderer adds materials and model lists, then seals both RSC8 sections.
The optional deformation writer populates the Base cage in a separate pass.
Unknown fields stay zero. Runtime compatibility remains unverified.
"""

import math
import struct

from . import vehicle_writer as wr
from .geometry import Resource


def create(stem: str, suffix: str, chassis) -> bytearray:
    """Allocate an independent fragment, including the authored rig and bounds."""
    wr.check_id(stem)
    wr.require(suffix in dict(wr.BODIES), "Invalid vehicle fragment suffix")
    wr.require(chassis is not None, "A vehicle fragment requires an authored chassis")
    name = stem + suffix.removesuffix(".zft")
    label = name.encode("ascii")

    # Keep the existing standalone layout. Only this writer owns the 16
    # bytes at +0x100. In a template this can be unrelated payload data.
    v = bytearray(0x110)
    struct.pack_into("<I", v, 0x100, len(chassis.joints))
    info = wr.alloc(v, 16 + 4 * 16)
    wr.link(v, 8, info)
    struct.pack_into("<BB", v, info + 8, 2, 2)

    arch = wr.alloc(v, 0xD0)
    drawable = wr.alloc(v, 0x110)
    shaders = wr.alloc(v, 128)
    wr.link(v, 16, arch)
    wr.link(v, 24, drawable)
    wr.link(v, drawable + 16, shaders)
    # One physical archetype and one drawable. Keep the vehicle class
    # sentinel separate from the authored group/child counts at +52.
    struct.pack_into("<HH", v, 48, 1, 1)
    struct.pack_into("<I", v, 184, 0x41010421)
    struct.pack_into("<5f", v, 192, -1, -1, -1, 1, .7)
    struct.pack_into("<H", v, 216, 0xFFFF)
    struct.pack_into("<I", v, arch + 16, 2)
    struct.pack_into("<II4I", v, arch + 40, 0x3F, 0, 0xFFFFFFFF, 0xFFFFFFFF, 0x10000, 0xFFFF)
    struct.pack_into("<4f", v, arch + 96, 1, 150, math.tau, 1)
    # Six aligned physics vectors follow the mass and inverse mass. Keep
    # their full storage separate from the drawable header.
    for i, scalar in enumerate((.02, .02, .01, .02, .02, .01)):
        struct.pack_into("<3f", v, arch + 112 + 16 * i, scalar, scalar, scalar)
    first = {"_hi.zft": 15., "_mid.zft": 30., ".zft": 9998.}[suffix]
    struct.pack_into("<4f", v, drawable + 112, first, 9998., 9998., 9998.)
    struct.pack_into("<I", v, drawable + 184, 3)
    plain = wr.alloc(v, label + b"\0")
    wr.link(v, 168, plain)
    wr.link(v, arch + 24, plain)
    wr.link(v, drawable + 168, wr.alloc(v, label + b".#ft\0"))

    # Chassis.write creates all collision groups, shape/child arrays, local
    # joint limits and the composite bound. No pre-existing groups are present.
    chassis.write(v)
    r = Resource(v, len(v))
    wr.identity(r, name)
    comp = r.ptr(arch + 32)
    # Initial sphere encloses the physical tree. The render pass expands
    # this to the union of the render and collision extents.
    struct.pack_into("<4f", v, 128, *r.array(comp + 64, "f", 3), r.u(comp + 20, "f"))
    return v


def draw_masks(v, levels):
    """Derive each active LOD's render mask from its assigned material instances."""
    r = Resource(v, len(v))
    shaders = wr.shader_addresses(r)
    o = r.ptr(24)
    for slot, groups in enumerate(levels):
        mask = 0
        for material, _ in groups:
            mask |= r.u(shaders[material] + 60, "H")
        wr.require(mask & 0xFF, "Missing drawable render buckets")
        struct.pack_into("<I", v, o + 128 + slot * 4, mask)

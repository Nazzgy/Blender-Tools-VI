"""Build complete vehicle effect declarations from authored material inputs.

The fixed sampler table and constant buffer keep the layout of the selected
effect even when only a few inputs are set. Unspecified values use neutral
scales or zero. In-game rendering of these defaults remains unverified.
"""

import math
import struct

from . import archive, shader_plan, textures, vehicle_writer as wr
from .profiles import joaat
from .vehicle_effects import DECLARATIONS, NULL_SAMPLERS, SHARED_DAMAGE
from .vehicle_writer import require


def _layout(role, effect):
    if "2lyr" in effect:
        maps = ["lyr0diffusetex", "lyr0materialatex", "lyr0normaltex"]
        constants = ["lyr0bumpiness", "lyr0fresnel", "lyr0uvset"]
    else:
        maps = ["diffusetex", "speculartex", "bumptex"]
        constants = ["bumpiness", "fresnel"]
    if role in shader_plan.EMISSION:
        maps.append("emissivetex")
        constants.append("emissivemultiplier")
    return tuple(map(joaat, maps)), tuple(map(joaat, constants))


_LAYOUTS = {
    (joaat(effect), bucket): _layout(role, effect)
    for role, (_, effect, bucket) in shader_plan.PRESETS.items()
}

_NEUTRAL = {
    joaat("bumpiness"): (1.0,),
    joaat("lyr0bumpiness"): (1.0,),
    joaat("lyr1bumpiness"): (1.0,),
    joaat("lyr0uvset"): (1.0,),
    joaat("lyr1uvset"): (1.0,),
    joaat("lyr1uvscale"): (1.0, 1.0),
    joaat("emissivemultiplier"): (1.0,),
}


def _validate(specs, images):
    require(0 < len(specs) <= 4096, "Invalid authored shader count")
    require(0 < len(images) <= 4096, "Invalid embedded image count")
    for effect, bucket, maps, values in specs:
        require(
            (effect, bucket) in _LAYOUTS and effect in DECLARATIONS,
            f"Unsupported authored shader {effect:08x}/{bucket}",
        )
        slots, constants = _LAYOUTS[effect, bucket]
        require(slots[0] in maps, "A base colour texture is required")
        require(set(maps).issubset(slots), f"Unsupported texture slot for {effect:08x}")
        require(set(values).issubset(constants), f"Unsupported constant for {effect:08x}")
        for name in maps.values():
            require(name in images, f"Missing embedded texture {name}")
        for key, value in values.items():
            require(
                len(value) == 1 and math.isfinite(value[0]) and abs(value[0]) <= 3.4028234663852886e38,
                f"Expected a finite float32 scalar for {key:08x}",
            )
    for name, (w, h, fmt, mips, payload) in images.items():
        require(
            name and name.isascii() and archive.name64(name) not in (0, 0x5D7A3A87CC19967D),
            "Invalid embedded texture key",
        )
        require(
            fmt in (71, 72, 77, 78, 83)
            and 1 <= min(w, h) <= max(w, h) <= 4096
            and not (w & (w - 1) or h & (h - 1)),
            f"Unsupported encoded texture {name}",
        )
        # Match the 4 KiB tiled layout used by surface_codec.encode.
        th, tw = textures.tile(textures.BC[fmt], 1).shape
        tail = next((i for i in range(mips) if w >> i <= 2 * tw and h >> i <= 4 * th), mips)
        _, size = textures.layout(w, h, fmt, 1, mips, tail)
        require(len(payload) == size, f"Wrong texture payload size for {name}")


def _texture_handle(v, name, shared=None):
    # External references carry texture type metadata but no image payload.
    # The loader relocates the tagged name chain in place. Sharing it with
    # a dictionary entry or another slot would relocate an address twice.
    if shared is not None:
        require(name is None, "Shared damage slot overlaps an authored texture")
        h32, h64 = shared
    elif name is not None:
        h32, h64 = joaat(name), archive.name64(name)
    else:
        h32, h64 = 0x5C74C225, 0x5D7A3A87CC19967D
    key = wr.alloc(v, 32)
    struct.pack_into("<4Q", v, key, 6, h32, wr.V + key + 5, h64)
    handle = wr.alloc(v, 80)
    struct.pack_into("<I", v, handle + 16, 0x980)
    wr.link(v, handle + 48, key + 16)
    struct.pack_into("<HHBBBBHH", v, handle + 60, 1, 1, 255, 0, 1, 0, 0, 1)
    return handle


def _shader(v, spec, damage=False):
    effect, bucket, maps, values = spec
    slots, fields = DECLARATIONS[effect]
    n = len(slots)
    count = n + len(fields)
    # Float vectors cannot straddle a 16-byte constant-buffer register.
    constants = bytearray()
    params = bytearray((1, n, 0, 0, count, 0, 0, 8))
    for i, key in enumerate(slots):
        params.extend(struct.pack("<II", key, i * 4))
    for key, width in fields:
        if len(constants) % 16 + width * 4 > 16:
            constants.extend(bytes(-len(constants) % 16))
        descriptor = 3 | (len(constants) << 8) | (width << 22)
        params.extend(struct.pack("<II", key, descriptor))
        components = values.get(key, _NEUTRAL.get(key, (0.0,) * width))
        require(len(components) == width, f"Wrong component count for {key:08x}")
        constants.extend(struct.pack(f"<{width}f", *components))
    constants.extend(bytes(-len(constants) % 16))
    texture_offset = 8 + len(constants)
    size = texture_offset + 8 * n + 32
    shader = wr.alloc(v, 64)
    data = wr.alloc(v, size)
    struct.pack_into("<II", v, shader, effect, 0x6D657461)
    wr.link(v, shader + 8, data)
    wr.link(v, data, data + 8)
    v[data + 8 : data + texture_offset] = constants
    wr.link(v, shader + 16, data + texture_offset)
    if effect == joaat("standard_vehicle_glass"):
        v[shader + 24] = 2
    wr.link(v, shader + 32, wr.alloc(v, params))
    struct.pack_into("<BHI", v, shader + 57, bucket, size, 0xFF00 | (1 << bucket))
    shared = SHARED_DAMAGE[effect] if damage else {}
    for i, key in enumerate(slots):
        if key not in NULL_SAMPLERS:
            handle = _texture_handle(v, maps.get(key), shared.get(key))
            wr.link(v, data + texture_offset + i * 8, handle)
    return shader


def write(v, phy, specs, images, *, damage_shaders=()):
    """Populate an empty drawable shader group and append its encoded images."""
    r = wr.Resource(v, len(v))
    group = r.ptr(r.ptr(24) + 16)
    require(group + 32 <= len(v) and not any(v[group + 8 : group + 32]), "Expected a new shader group")
    _validate(specs, images)
    require(all(0 <= i < len(specs) and specs[i][0] in SHARED_DAMAGE for i in damage_shaders),
            "Unsupported shared damage shader")
    wr.dictionary(v, phy, group, images)
    records = [_shader(v, spec, i in damage_shaders) for i, spec in enumerate(specs)]
    wr.table(v, group + 16, wr.pointers(records), len(records))
    verify_ownership(wr.Resource(v, len(v)))


def verify_damage(r, selected):
    """Resolve each selected material through its serialized parameter list."""
    shaders = wr.shader_addresses(r)
    for i in selected:
        require(0 <= i < len(shaders), "Missing damage material")
        shader = shaders[i]
        bindings = SHARED_DAMAGE.get(r.u(shader))
        require(bindings, "Unsupported damage material")
        fields, n = wr.params(r, shader)
        slots = dict(fields[:n])
        for key, ids in bindings.items():
            require(key in slots and slots[key] % 4 == 0 and slots[key] // 4 < n,
                    "Missing damage sampler")
            ref = wr.reference(r, shader, slots[key] // 4)
            require(ref and (r.u(ref[1] - 8), r.u(ref[1] + 8, "Q")) == ids,
                    f"Wrong shared damage binding for {key:08x}")


def verify_ownership(r):
    """Every texture slot needs a separately relocatable handle and name."""
    dictionary = r.ptr(r.ptr(r.ptr(24)+16)+8)
    objects = r.pointers(dictionary+48, r.u(dictionary+56, "H"))
    names = {r.ptr(obj+48) for obj in objects}
    handles = set(objects)
    for shader in wr.shader_addresses(r):
        _, n = wr.params(r, shader)
        for i in range(n):
            if not r.u(r.ptr(shader+16)+i*8, "Q"):
                continue
            ref = wr.reference(r, shader, i)
            require(ref is not None, "Missing texture name")
            handle, key = ref
            require(handle not in handles and key not in names, "Shared relocatable texture record")
            require(key >= 16 and key+16 <= r.end and r.u(key-16, "Q") == 6
                    and r.u(key, "Q") == wr.V+key-11, "Invalid texture name chain")
            handles.add(handle)
            names.add(key)

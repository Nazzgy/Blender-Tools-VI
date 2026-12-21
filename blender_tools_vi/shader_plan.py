"""Translate supported live Principled inputs to vehicle effect bindings."""

from dataclasses import dataclass
import hashlib
import numpy as np
from . import surface_codec
from .profiles import joaat
from .vehicle_uv import texture_uv_binding
from .vehicle_writer import require

# Material role, effect, draw bucket. Several roles intentionally share an effect.
PRESETS = {
    "STANDARD": ("Paint / opaque colour", "standard_vehicle", 0),
    "BODY": ("Body / two layers", "standard_vehicle_2lyr", 0),
    "TRIM": ("Trim / metal", "standard_vehicle", 0),
    "TYRE": ("Rubber / tyre", "standard_vehicle", 0),
    "GLASS": ("Window glass", "standard_vehicle_glass", 1),
    "ALPHA": ("Lens / transparent", "standard_vehicle_alpha", 1),
    "CUTOUT": ("Cutout", "standard_vehicle", 3),
    "EMISSION": ("Lamps / displays", "standard_vehicle_emissive_layer", 0),
    "EMIT_CUT": ("Emissive cutout", "standard_vehicle_emissive_layer", 3),
    "LIGHT": ("Emissive bones", "standard_vehicle_emissive_animated_bones", 0),
    "REFLECTOR": ("Reflector", "standard_vehicle_2lyr_reflector", 0),
    "DECAL": ("Two-layer decal", "standard_vehicle_2lyr_decal", 2),
    "BODY_CUT": ("Two-layer cutout", "standard_vehicle_2lyr_cutout", 3),
}
EMISSION = {"LIGHT", "EMISSION", "EMIT_CUT"}
SOCKETS = ("Base Color", "Metallic", "Roughness", "Normal", "Alpha", "Emission Color")


def principled(mat):
    require(mat and mat.use_nodes, "Select a node-based material")
    output = next(
        (n for n in mat.node_tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None
    )
    links = output.inputs["Surface"].links if output else []
    require(
        links and links[0].from_node.type == "BSDF_PRINCIPLED",
        f"{mat.name}: connect Principled BSDF directly to Material Output or bake first",
    )
    return links[0].from_node


def suggest(mat):
    b = principled(mat)
    if b.inputs["Emission Color"].is_linked or b.inputs["Emission Strength"].default_value > 0:
        return "EMIT_CUT" if b.inputs["Alpha"].is_linked else "EMISSION"
    if "windows" in mat.name.lower() or mat.get("vi_preview_surface") == "Glass":
        return "GLASS"
    if mat.name.lower().startswith("glass."):
        return "ALPHA"
    if b.inputs["Alpha"].is_linked:
        return "CUTOUT"
    if b.inputs["Alpha"].default_value < 0.999:
        return "ALPHA"
    if mat.get("vi_preview_surface") in ("Trim", "Metal", "Wheel"):
        return "TRIM"
    if mat.get("vi_preview_surface") in ("Rubber", "Tire"):
        return "TYRE"
    return "STANDARD"


def role(mat):
    value = mat.btvi_surface.preset
    return suggest(mat) if value == "AUTO" else value


def images(socket, visited=None):
    if visited is None:
        visited = set()
    for edge in socket.links:
        n = edge.from_node
        require(not n.mute, f"Unmute or remove {n.name} before exporting")
        if n in visited:
            continue
        visited.add(n)
        if n.type == "TEX_IMAGE":
            yield n
        elif n.type != "VERTEX_COLOR":
            for src in n.inputs:
                if src.enabled:
                    yield from images(src, visited)


def linear_rgb(value):
    return tuple(float(x) for x in value[:3])


def signal(socket, mapping=None):
    # Expression tree with one texture domain. Vertex colour remains a vertex attribute.
    if not socket.is_linked:
        v = socket.default_value
        return float(v) if not hasattr(v, "__len__") else linear_rgb(v)
    link = socket.links[0]
    n = link.from_node
    if n.type == "TEX_IMAGE":
        require(n.image is not None, f"Missing image on {n.name}")
        require(
            n.projection == "FLAT" and n.image.source in ("FILE", "GENERATED"),
            f"Bake {n.name} to a flat 2D image",
        )
        return ("image", n.image, (link.from_socket.name, (mapping or {}).get(n)))
    if n.type == "VERTEX_COLOR":
        return 1.0 if link.from_socket.name == "Alpha" else (1.0, 1.0, 1.0)
    if n.type == "NORMAL_MAP":
        require(n.space == "TANGENT", "Only tangent normals can use BumpTex")
        return signal(n.inputs["Color"], mapping)
    if n.type in ("SEPARATE_COLOR", "SEPRGB"):
        require(getattr(n, "mode", "RGB") == "RGB", "Bake non-RGB channel splits")
        return ("channel", signal(n.inputs[0], mapping), list(n.outputs).index(link.from_socket))
    if n.type == "MATH" and n.operation in ("MULTIPLY", "LESS_THAN", "SUBTRACT"):
        return (n.operation, signal(n.inputs[0], mapping), signal(n.inputs[1], mapping))
    if n.type in ("MIX", "MIX_RGB") and n.blend_type == "MULTIPLY":
        a, b, c = [a for a in n.inputs if a.enabled]
        require(not a.is_linked and a.default_value == 1, "Bake partial mixes before export")
        return ("MULTIPLY", signal(b, mapping), signal(c, mapping))
    if n.type in ("VALUE", "RGB"):
        val = link.from_socket.default_value
        return float(val) if n.type == "VALUE" else linear_rgb(val)
    raise ValueError(f"Bake unsupported node {n.name} ({n.type})")


def evaluate(expr, cache):
    if not isinstance(expr, tuple) or not isinstance(expr[0], str):
        return np.asarray(expr, dtype="f")
    op, a, b = expr
    if op == "image":
        if a not in cache:
            w, h = a.size
            require(
                1 <= max(w, h) <= 4096 and min(w, h) > 0 and not (w & (w - 1) or h & (h - 1)),
                f"{a.name}: expected power-of-two dimensions up to 4096",
            )
            raw = np.empty(w * h * 4, "f")
            a.pixels.foreach_get(raw)
            require(np.isfinite(raw).all(), f"{a.name}: non-finite pixel")
            cache[a] = raw.reshape(h, w, 4)[::-1]
        pixels = cache[a]
        channel, transform = b
        if transform:
            (sx, sy), (tx, ty) = transform
            h, w = pixels.shape[:2]
            # Bake the mapped image into the common UV tile, in linear space.
            for axis, length, scale, shift in ((1, w, sx, tx), (0, h, sy, 1 - sy - ty)):
                if scale == 1 and shift == 0:
                    continue
                q = (np.arange(length) + 0.5) * scale + length * shift - 0.5
                index = np.floor(q).astype(int)
                factor = (q - index).astype("f").reshape((1, -1, 1) if axis else (-1, 1, 1))
                pixels = (
                    pixels.take(index, axis, mode="wrap") * (1 - factor)
                    + pixels.take(index + 1, axis, mode="wrap") * factor
                )
        return pixels[:, :, 3] if channel == "Alpha" else pixels[:, :, :3]
    x = evaluate(a, cache)
    if op == "channel":
        return x[..., b]
    y = evaluate(b, cache)
    if op == "MULTIPLY":
        return x * y
    if op == "SUBTRACT":
        return x - y
    if op == "LESS_THAN":
        return (x < y).astype("f")
    raise ValueError(op)


def dimensions(values):
    shapes = {a.shape[:2] for a in values if a.ndim >= 2}
    require(len(shapes) <= 1, "Bake channels with different resolutions to one size")
    return next(iter(shapes), (4, 4))


def pixels(kind, inputs):
    cache = {}
    values = [evaluate(e, cache) for e in inputs]
    h, w = dimensions(values)
    rgba = np.full((h, w, 4), 255, "B")

    def byte(a):
        return np.rint(np.clip(a, 0, 1) * 255).astype("B")

    if kind == "surface":
        for i, a in enumerate(values):
            rgba[:, :, i] = byte(a)
        return rgba, 71
    if kind == "normal":
        rgba[:, :, :3] = byte(values[0])
        return rgba, 83
    rgba[:, :, :3] = byte(surface_codec.to_srgb(values[0]))
    if len(values) > 1:
        rgba[:, :, 3] = byte(values[1])
    return rgba, 78 if rgba[:, :, 3].min() < 255 else 72


class ImagePool:
    def __init__(self, stem, limit):
        self.stem = stem
        self.limit = limit
        self.encoded = {}
        self.cache = {}

    def add(self, kind, *args):
        sig = (kind, args)
        if sig not in self.cache:
            rgba, fmt = pixels(kind, args)
            while max(rgba.shape[:2]) > self.limit:
                rgba = surface_codec.reduce_level(rgba, fmt == 83, fmt in (72, 78))
            h, w = rgba.shape[:2]
            digest = hashlib.sha256(f"{w} {h} {fmt}".encode())
            digest.update(rgba)
            k = self.stem + "_" + digest.hexdigest()[:20]
            if k not in self.encoded:
                mips, _, raw = surface_codec.encode(rgba, fmt)
                self.encoded[k] = (w, h, fmt, mips, raw)
            self.cache[sig] = k
        return self.cache[sig]


@dataclass
class MaterialPlan:
    mat: object
    preset: str
    uv: tuple
    image_nodes: dict
    maps: dict
    values: dict
    attribute: str

    def compile(self, pool):
        _, effect, bucket = PRESETS[self.preset]
        bindings = {joaat(k): pool.add(*v) for k, v in self.maps.items()}
        return joaat(effect), bucket, bindings, {joaat(k): v for k, v in self.values.items()}


def plan(mat, mesh):
    bs = principled(mat)
    preset = role(mat)
    _, effect, bucket = PRESETS[preset]
    layer = "2lyr" in effect
    slots = {k: list(images(bs.inputs[k])) for k in SOCKETS}
    uv = None
    transforms = {}
    for nodes in slots.values():
        for n in nodes:
            require(n.image is not None, f"Missing image on {n.name}")
            binding = texture_uv_binding(mesh, n)
            require(uv is None or uv[0] == binding[0], "Bake mismatched UV sets in one material")
            transforms[n] = binding[1:]
            uv = binding
    mapping = {}
    if len(set(transforms.values())) > 1:
        uv = (uv[0], (1, 1), (0, 0))
        mapping = {n: v for n, v in transforms.items() if v != uv[1:]}
        require(
            all(n.extension == "REPEAT" for n in mapping), "Only repeating image mappings can be baked"
        )
    if uv is None:
        uv = (next((i for i, l in enumerate(mesh.uv_layers) if l.active_render), 0), (1, 1), (0, 0))
    require(
        preset in EMISSION
        or (not slots["Emission Color"] and not bs.inputs["Emission Strength"].default_value),
        "Choose an emissive preset or disconnect Emission Color",
    )
    require(
        bucket in (1, 2, 3)
        or (not bs.inputs["Alpha"].is_linked and bs.inputs["Alpha"].default_value == 1),
        "Use an alpha, decal or cutout preset for linked opacity",
    )
    color = signal(bs.inputs["Base Color"], mapping)
    alpha = signal(bs.inputs["Alpha"], mapping)
    maps = {
        "lyr0diffusetex" if layer else "diffusetex": ("color", color, alpha),
        "lyr0materialatex" if layer else "speculartex": (
            "surface",
            signal(bs.inputs["Metallic"], mapping),
            signal(bs.inputs["Roughness"], mapping),
        ),
    }
    values = {}
    if bs.inputs["Normal"].is_linked:
        n = bs.inputs["Normal"].links[0].from_node
        require(
            n.type == "NORMAL_MAP" and not n.inputs["Strength"].is_linked,
            "Use a tangent Normal Map with constant strength",
        )
        maps["lyr0normaltex" if layer else "bumptex"] = ("normal", signal(bs.inputs["Normal"], mapping))
        values["lyr0bumpiness" if layer else "bumpiness"] = (n.inputs["Strength"].default_value,)
    else:
        # A template may have a dashboard or upholstery normal in this slot.
        maps["lyr0normaltex" if layer else "bumptex"] = ("normal", (0.5, 0.5, 1.0))
    if preset in EMISSION:
        maps["emissivetex"] = ("color", signal(bs.inputs["Emission Color"], mapping))
        require(not bs.inputs["Emission Strength"].is_linked, "Bake animated emission strength")
        values["emissivemultiplier"] = (bs.inputs["Emission Strength"].default_value,)
    opts = mat.btvi_surface
    if opts.override_fresnel:
        values["lyr0fresnel" if layer else "fresnel"] = (opts.fresnel,)
    if layer:
        values["lyr0uvset"] = (opts.layer_uv,)
    attribute = next(
        (
            n.layer_name
            for n in mat.node_tree.nodes
            if n.type == "VERTEX_COLOR" and any(s.is_linked for s in n.outputs)
        ),
        None,
    )
    return MaterialPlan(mat, preset, uv, slots, maps, values, attribute)

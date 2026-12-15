"""Attach texture bindings emitted by the optional btvi-model companion."""
import json
import re

import bpy
from mathutils import Vector

from . import profiles, vehicle
import numpy as np


def unpack_normal(img):
    # BC5 stores tangent X and Y. Recover positive Z for the Normal Map node.
    pixels = np.empty(len(img.pixels), dtype=np.float32)
    img.pixels.foreach_get(pixels)
    rgba = pixels.reshape((-1, 4))
    xy = rgba[:, :2] * 2 - 1
    rgba[:, 1] = 1 - rgba[:, 1]  # Convert DirectX tangent Y for Blender.
    rgba[:, 2] = 0.5 + 0.5 * np.sqrt(np.maximum(0, 1 - np.sum(xy * xy, axis=1)))
    rgba[:, 3] = 1.0
    img.pixels.foreach_set(pixels)
    img.update()


def attach(collection, glb, cache):
    sidecar = glb.with_suffix("").with_suffix(".maps.json")
    if not sidecar.is_file():
        return
    slots = {}
    for obj in collection.all_objects:
        if obj.type != "MESH":
            continue
        for mat in obj.data.materials:
            if mat and mat.use_nodes:
                slots.setdefault(mat.name.split(".")[0], set()).add(mat)
    mapped = 0
    bindings = json.loads(sidecar.read_text(encoding="utf8"))
    for binding in bindings:
        if "shader" in binding:
            for mat in slots.get(binding["material"], ()):
                mat["btvi_shader"] = binding["shader"]
            continue
        code = binding["image"]
        usage = binding["usage"]
        if not re.fullmatch("[0-9a-f]{16}", code) or binding["material"] not in slots:
            continue
        normal = usage == "BumpTex" and binding["dxgi"] == 83
        key = (code, usage)
        if key not in cache:
            img = bpy.data.images.load(str(glb.parent / (code + ".png")), check_existing=False)
            img.name = f"{usage} {code}"
            img.colorspace_settings.name = "Non-Color"
            img.alpha_mode = "CHANNEL_PACKED"
            if normal:
                unpack_normal(img)
            img.pack()
            cache[key] = img
        img = cache[key]
        for mat in slots[binding["material"]]:
            tree = mat.node_tree
            shader = next((n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if not shader:
                continue
            if usage in ("Lyr0DiffuseTex", "EmissiveTex"):
                continue
            tex = tree.nodes.new("ShaderNodeTexImage")
            tex.image = img
            tex.label = usage
            tex.location = shader.location + Vector((-780, {"BumpTex": -420, "SpecularTex": -780}.get(usage, -880)))
            mat["btvi_" + usage] = binding["hash"]
            if normal and max(img.size) > 4 and not shader.inputs["Normal"].is_linked:
                node = tree.nodes.new("ShaderNodeNormalMap")
                node.location = shader.location + Vector((-350, -420))
                tree.links.new(tex.outputs["Color"], node.inputs["Color"])
                tree.links.new(node.outputs["Normal"], shader.inputs["Normal"])
                mapped += 1
            elif usage == "SpecularTex" and specular(mat, shader, tex):
                pass
            else:
                tex.label += " (reference)"
                tex.hide = True
    for group in slots.values():
        for mat in group:
            finish(mat)
    collection["btvi_normals"] = mapped


GLASS = {"fa9cc069", "886e660c", "4917c9a9", "389206d1", "31212453", "c53bc240"}
SINGLE = {"412da645", "57be4390", "61e3642d", "29648098", "5a693bbe"}
MASKS = {"bd71bdbf", "fc34f08b"}


def effect(mat):
    return mat.get("shader_name_hash") or mat.get("btvi_shader", "")


def node(tree, kind, shader, label, x, y):
    result = tree.nodes.new(kind)
    result.location = shader.location + Vector((x, y))
    result.label = label
    return result


def specular(mat, shader, tex):
    # A preview for these vehicle effects only. Do not treat blue as universal AO.
    key = effect(mat)
    if key not in SINGLE | GLASS:
        return False
    tree = mat.node_tree
    tex.label = "SpecularTex"
    tex.location = shader.location + Vector((-900, -820))
    split = node(tree, "ShaderNodeSeparateColor", shader, "Linear channels", -490, -820)
    tree.links.new(tex.outputs["Color"], split.inputs[0])
    tree.links.new(split.outputs[1], shader.inputs["Roughness"])
    if key in SINGLE:
        tree.links.new(split.outputs[0], shader.inputs["Metallic"])
    else:
        shader.inputs["Metallic"].default_value = 0
    return True


def finish(mat):
    tree = mat.node_tree
    shader = next((n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not shader:
        return
    key = effect(mat)
    if key in MASKS:
        output = next((n for n in tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None)
        if output:
            mask = node(tree, "ShaderNodeBsdfTransparent", shader, "Game mask only", 0, 170)
            tree.links.new(mask.outputs[0], output.inputs["Surface"])
            mat.diffuse_color = (0, 0, 0, 0)
    elif key in GLASS:
        shader.inputs["IOR"].default_value = 1.5
        if not shader.inputs["Alpha"].is_linked:
            for tex in tree.nodes:
                if tex.type == "TEX_IMAGE" and tex.outputs["Color"].is_linked and any(
                        link.to_socket == shader.inputs["Base Color"] for link in tex.outputs["Color"].links):
                    tree.links.new(tex.outputs["Alpha"], shader.inputs["Alpha"])
                    break
    elif key in {"03b27476", "4f1964cc", "c5cdbdd2", "570fcace"}:
        shader.inputs["Metallic"].default_value = 1
        shader.inputs["Roughness"].default_value = 0.21 if key.startswith("03") else 0.33
        if not shader.inputs["Base Color"].is_linked:
            shader.inputs["Base Color"].default_value = (0.46, 0.47, 0.49, 1)
    elif key in {"99ad6fc9", "b994d670", "42ac0460"}:
        if not shader.inputs["Base Color"].is_linked:
            shader.inputs["Base Color"].default_value = (0.023, 0.025, 0.027, 1)
        shader.inputs["Roughness"].default_value = 0.79
    elif key in {"4aa38282", "476ac73a", "697bdce1"}:
        shader.inputs["Coat Weight"].default_value = 0.75
        shader.inputs["Coat Roughness"].default_value = 0.13
        shader.inputs["Roughness"].default_value = 0.32


def surface_attributes(mesh, table):
    color = mesh.color_attributes.get("_COLOR0")
    if not color or color.domain != "POINT":
        return False
    rgba = np.empty(4 * len(mesh.vertices), dtype=np.float32)
    color.data.foreach_get("color", rgba)
    ids = np.rint(rgba[3::4] * 255).clip(0, 255).astype(np.int32)
    values = np.asarray(table, dtype=np.float32)[ids]
    for i, name in enumerate(("VI Low", "VI High", "VI Coat")):
        attr = mesh.attributes.get(name) or mesh.attributes.new(name, "FLOAT_VECTOR", "POINT")
        attr.data.foreach_set("vector", values[:, i, :].flatten())
    return True


def layered(tree, shader, tex):
    tex.location = shader.location + Vector((-1360, -820))
    tex.label = "Layer 0 • Metallic / Roughness / Occlusion"
    attrs = []
    for i, name in enumerate(("VI Low", "VI High", "VI Coat")):
        a = node(tree, "ShaderNodeAttribute", shader, name, -1050, -510 - 240*i)
        a.attribute_name = name
        attrs.append(a.outputs["Vector"])
    mix = node(tree, "ShaderNodeMix", shader, "Part surface range", -770, -580)
    mix.data_type = "VECTOR"
    mix.factor_mode = "NON_UNIFORM"
    tree.links.new(tex.outputs["Color"], mix.inputs[1])
    tree.links.new(attrs[0], mix.inputs[4])
    tree.links.new(attrs[1], mix.inputs[5])
    for y, value, names in [(-580, mix.outputs[1], ("Metallic", "Roughness")),
                            (-1000, attrs[2], ("Coat Weight", "Coat Roughness"))]:
        separate = node(tree, "ShaderNodeSeparateXYZ", shader, " / ".join(names), -410, y)
        tree.links.new(value, separate.inputs[0])
        for i, name in enumerate(names):
            tree.links.new(separate.outputs[i], shader.inputs[name])


def enhance(collection, glb, work=None, cache=None):
    if work is None:
        work = glb.parent.parent
    if cache is None:
        cache = {}
    meta = vehicle.metadata(glb)
    model = meta["vehicle"]
    objects = [o for o in collection.all_objects if o.type == "MESH"]
    mats = {m for obj in objects for m in obj.data.materials if m and m.use_nodes}
    names = {m.get("classification", {}).get("part_set") for m in mats} - {None}
    tables = vehicle.read_tables(work, f"{profiles.joaat(model):08x}", meta["parts_key"], names)
    ready = set()
    for obj in objects:
        for mat in obj.data.materials:
            key = mat.get("classification", {}).get("part_set") if mat else None
            if key in tables and surface_attributes(obj.data, tables[key]):
                ready.add(mat)
    count = 0
    for mat in mats:
        finish(mat)
        tree = mat.node_tree
        shader = next((n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if not shader:
            continue
        for binding in mat.get("textures", []):
            usage = binding.get("param_name")
            if usage not in ("speculartex", "lyr0materialatex"):
                continue
            if usage == "lyr0materialatex" and mat not in ready:
                continue
            if usage == "speculartex" and effect(mat) not in SINGLE | GLASS:
                continue
            path = (glb.parent / (binding.get("png") or "")).resolve()
            if not path.is_relative_to(glb.parent.resolve()) or not path.is_file() or path.suffix != ".png":
                continue
            if path not in cache:
                img = bpy.data.images.load(str(path), check_existing=False)
                img.colorspace_settings.name = "Non-Color"
                img.alpha_mode = "CHANNEL_PACKED"
                img.pack()
                cache[path] = img
            tex = tree.nodes.new("ShaderNodeTexImage")
            tex.image = cache[path]
            if usage == "speculartex":
                specular(mat, shader, tex)
            else:
                layered(tree, shader, tex)
                count += 1
    collection["btvi_surfaces"] = count
    print("BTVI surfaces", count, "materials", len(mats), "parts", len(ready))

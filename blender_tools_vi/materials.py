"""Attach texture bindings emitted by the optional btvi-model companion."""
import json
import re

import bpy
from mathutils import Vector
import numpy as np


def unpack_normal(img):
    # BC5 stores tangent X and Y. Recover positive Z for the Normal Map node.
    pixels = np.empty(len(img.pixels), dtype=np.float32)
    img.pixels.foreach_get(pixels)
    rgba = pixels.reshape((-1, 4))
    xy = rgba[:, :2] * 2 - 1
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
    for binding in json.loads(sidecar.read_text(encoding="utf8")):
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
            else:
                tex.label += " (reference)"
                tex.hide = True
    collection["btvi_normals"] = mapped

"""Build native material nodes and pack images in the scene."""
import bpy
import numpy as np
from .profiles import joaat
from mathutils import Vector

GLASS = {"fa9cc069", "886e660c", "4917c9a9", "389206d1", "31212453", "c53bc240"}
SINGLE = {"412da645", "57be4390", "61e3642d", "29648098", "5a693bbe"}
MASKS = {"bd71bdbf", "fc34f08b", "469ebe36"}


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


def layered(tree, shader, tex):
    tex.location = shader.location + Vector((-1360, -820))
    tex.label = "Layer 0 â€˘ Metallic / Roughness / Occlusion"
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



def image_node(textures, key, color, label, tree, shader, y):
    if not key:
        return None
    cache = textures.images
    if (key,color) not in cache:
        pixels = textures.pixels(key)
        if pixels is None or isinstance(pixels,list):
            return None
        h,w = pixels.shape[:2]
        is_float = pixels.dtype.kind == "f"
        rgba = np.flipud(pixels).astype(np.float32)
        if not is_float:
            rgba /= 255
        img = bpy.data.images.new(f"{label} {key:016x}",w,h,alpha=True,is_data=not color,float_buffer=is_float)
        img.alpha_mode = "CHANNEL_PACKED"
        img.colorspace_settings.name = "sRGB" if color else "Non-Color"
        if color:
            rgb = rgba[:,:,:3]
            rgb[:] = np.where(rgb <= .04045,rgb/12.92,((rgb+.055)/1.055)**2.4)
        img.pixels.foreach_set(rgba.ravel())
        img.update()
        img.pack()
        cache[key,color] = img
    tex = node(tree,"ShaderNodeTexImage",shader,label,-950,y)
    tex.image = cache[key,color]
    return tex


def palette_nodes(vehicle, maps, tree, shader, paint):
    if not isinstance(vehicle.palette, list):
        return
    detail = image_node(vehicle.textures, maps.get(0x346394EA), False, "Lyr0DiffuseTex", tree, shader, 720)
    if not detail:
        return
    detail.location = shader.location + Vector((-1620, 800))
    split = node(tree, "ShaderNodeSeparateColor", shader, "Tone from green", -1250, 830)
    tree.links.new(detail.outputs["Color"], split.inputs[0])
    source = node(tree, "ShaderNodeAttribute", shader, "Palette row and mask", -1530, 440)
    source.attribute_name = "VI Palette"
    channels = node(tree, "ShaderNodeSeparateXYZ", shader, "Row / use palette", -1250, 430)
    tree.links.new(source.outputs["Vector"], channels.inputs[0])
    uv = node(tree, "ShaderNodeCombineXYZ", shader, "Palette UV", -1020, 660)
    tree.links.new(split.outputs[1], uv.inputs[0])
    tree.links.new(channels.outputs[0], uv.inputs[1])
    images = vehicle.textures.images
    if "palette" not in images:
        pixels = np.vstack(vehicle.palette)
        height,width = pixels.shape[:2]
        image = bpy.data.images.new("VI Vehicle Palette",width,height,alpha=True,is_data=True)
        image.colorspace_settings.name = "Non-Color"
        image.alpha_mode = "CHANNEL_PACKED"
        image.pixels.foreach_set((np.flipud(pixels).astype(np.float32)/255).ravel())
        image.pack()
        images["palette"] = image
    tex = node(tree, "ShaderNodeTexImage", shader, "Vehicle palette", -810, 760)
    tex.image = images["palette"]
    tex.extension = "EXTEND"
    mix = node(tree, "ShaderNodeMixRGB", shader, "Part or palette", -290, 530)
    tree.links.new(uv.outputs[0],tex.inputs[0])
    tree.links.new(channels.outputs[1],mix.inputs[0])
    tree.links.new(paint.outputs["Color"],mix.inputs[1])
    tree.links.new(tex.outputs["Color"],mix.inputs[2])
    tree.links.new(mix.outputs[0],shader.inputs["Base Color"])


def create(vehicle, effect_id, maps, label):
    key = f"{effect_id:08x}"
    mat = bpy.data.materials.new(f"{label} | {key}")
    mat.use_nodes = True
    mat["btvi_shader"] = key
    for parameter, image in maps.items():
        name = "TintPaletteTex" if parameter == 0x2C8D7182 else f"{parameter:08x}"
        mat["btvi_tex_" + name] = f"{image:016x}"
        if not vehicle.textures.contains(image):
            vehicle.textures.missing.add(image)
    tree = mat.node_tree
    bs = next(n for n in tree.nodes if n.type=="BSDF_PRINCIPLED")
    bs.inputs["Base Color"].default_value = (.16,.16,.17,1)
    finish(mat)
    if key in MASKS:
        return mat
    tex = vehicle.textures
    is_layer = 0x2BB2EDE8 in maps and bool(vehicle.parts) and key not in {
        "99ad6fc9","b994d670","42ac0460","c5cdbdd2","570fcace","03b27476","4f1964cc"}
    if is_layer:
        paint = node(tree,"ShaderNodeVertexColor",bs,"Part colour",-540,260)
        paint.layer_name = "VI Paint"
        tree.links.new(paint.outputs["Color"],bs.inputs["Base Color"])
        palette_nodes(vehicle,maps,tree,bs,paint)
        surface = image_node(tex,maps.get(0x2BB2EDE8),False,"Layer 0",tree,bs,-820)
        if surface:
            layered(tree,bs,surface)
    else:
        diffuse = image_node(tex,maps.get(0xC8E8C282),True,"DiffuseTex",tree,bs,360)
        if diffuse:
            tree.links.new(diffuse.outputs["Color"],bs.inputs["Base Color"])
            if key in GLASS or key=="412da645":
                tree.links.new(diffuse.outputs["Alpha"],bs.inputs["Alpha"])
        if key in GLASS:
            bs.inputs["Roughness"].default_value = .05
            if not diffuse:
                bs.inputs["Alpha"].default_value = .3
        spec = image_node(tex,maps.get(0xC6F46E79),False,"SpecularTex",tree,bs,-830)
        if spec:
            specular(mat,bs,spec)
    normal = image_node(tex,maps.get(0x1E77BF4C) or maps.get(joaat("lyr0normaltex")),
                        False,"Normal",tree,bs,-110)
    if normal and max(normal.image.size)>4:
        bump = node(tree,"ShaderNodeNormalMap",bs,"Tangent normal",-470,-130)
        tree.links.new(normal.outputs["Color"],bump.inputs["Color"])
        tree.links.new(bump.outputs["Normal"],bs.inputs["Normal"])
    # Keep the shared texture available for inspection, without guessing a socket.
    if 0x7BACE7BD in maps:
        extra = image_node(tex,maps[0x7BACE7BD],False,"0x7BACE7BD (reference)",tree,bs,-1410)
        if extra:
            extra.hide = True
    mat.diffuse_color = bs.inputs["Base Color"].default_value
    return mat


def attributes(mesh, slots, parts):
    for index in (24,25,26):
        if index in slots and slots[index].shape[1]==4:
            attr = mesh.color_attributes.new(name=f"_COLOR{index-24}",type="BYTE_COLOR",domain="POINT")
            attr.data.foreach_set("color",(slots[index].astype(np.float32)/255).ravel())
    if not parts or 24 not in slots or slots[24].shape[1]!=4:
        return
    ids = slots[24][:,3]
    attr = mesh.color_attributes.new(name="VI Paint",type="FLOAT_COLOR",domain="POINT")
    attr.data.foreach_set("color",np.asarray([p[0] for p in parts],np.float32)[ids].ravel())
    for i,name in enumerate(("VI Low","VI High","VI Coat","VI Palette"),1):
        field = mesh.attributes.new(name,"FLOAT_VECTOR","POINT")
        field.data.foreach_set("vector",np.asarray([p[i] for p in parts],np.float32)[ids].ravel())

"""Vehicle export helpers for Blender corner attributes and measured ZFT UV formats."""
import math
import struct


def corners(mesh):
    """Split by position index, polygon material and all UV layers, including seams."""
    mesh.calc_loop_triangles()
    layers = list(mesh.uv_layers)
    indices = {}
    faces = []
    for tri in mesh.loop_triangles:
        face = []
        for vertex, loop in zip(tri.vertices, tri.loops):
            uv = tuple(tuple(layer.data[loop].uv) for layer in layers)
            key = (vertex, tri.material_index, uv)
            face.append(indices.setdefault(key, len(indices)))
        faces.append(face)
    return list(indices), faces


def encode_uv(uv, width):
    """Invert Resource.mesh's V flip. Reject overflow instead of wrapping a triangle."""
    u, v = uv
    v = 1 - v
    if not (math.isfinite(u) and math.isfinite(v)):
        raise ValueError("Non-finite UV")
    if width == 8:
        return struct.pack("<ff", u, v)
    if width != 4:
        raise ValueError("Unsupported UV width")
    if not all(-4 <= x <= 32767 / 8192 for x in (u, v)):
        raise ValueError("UV outside signed fixed-point range")
    return struct.pack("<hh", round(u * 8192), round(v * 8192))

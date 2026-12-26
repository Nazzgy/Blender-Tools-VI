"""Experimental HWGV records for independently authored, bone-bound window panes."""

import math
import struct
import numpy as np
from . import vehicle_box_mesh

from . import vehicle_shatter as maps
from .profiles import joaat
from .vehicle_writer import alloc, check_span, link, require, shader_addresses

GLASS = joaat("standard_vehicle_glass")
HEADER = 112


def panes(chassis):
    return [
        (i, s) for i, s in enumerate(chassis.shapes) if s.surface in ("SIDE_GLASS", "WINDSCREEN")
    ]


def group_order(chassis):
    """Keep side glass attached to its door. Sibling groups must be contiguous."""
    roots, children, parents = ["chassis"], [], {}
    found = False
    for bone, shapes in chassis.groups.items():
        if bone == "chassis":
            require(
                not any(c.surface in ("SIDE_GLASS", "WINDSCREEN") for c in shapes),
                "Give each window its own bone",
            )
            continue
        parent = "chassis"
        if any(c.surface in ("SIDE_GLASS", "WINDSCREEN") for c in shapes):
            found = True
            require(len(shapes) == 1 and shapes[0].kind == 3, f"{bone}: expected one window box")
            require(
                bone.startswith("window_") or bone in ("windscreen", "windscreen_r"),
                f"{bone}: use a dedicated window bone",
            )
            ancestor = chassis.joints[chassis.ids[bone]].parent
            while ancestor > 0 and chassis.joints[ancestor].name not in chassis.groups:
                ancestor = chassis.joints[ancestor].parent
            parent = chassis.joints[ancestor].name
            require(
                parent == "chassis" or parent.startswith("door_"),
                f"{bone}: unsupported window parent {parent}",
            )
        parents[bone] = parent
        (roots if parent == "chassis" else children).append(bone)
    require(found, "Assign a glass surface to a window box")
    return roots + [
        child for root in roots for child in children if parents[child] == root
    ], parents


def projection(points, name):
    """Project in model space. U runs across a pane and V towards its lower edge."""
    require(np.isfinite(points).all() and len(points) >= 3, f"{name}: invalid glass positions")
    center = points.mean(0)
    _, s, axes = np.linalg.svd(points - center, full_matrices=False)
    require(s[1] > 1e-5, f"{name}: degenerate pane")
    normal = axes[-1]
    u = np.cross(normal, [0.0, 0.0, 1.0])
    require(np.linalg.norm(u) > 1e-4, f"{name}: horizontal glass is unsupported")
    u /= np.linalg.norm(u)
    if (u[0] if name.startswith("windscreen") else -u[1]) < 0:
        u = -u
    v = np.cross(u, normal)
    if v[2] > 0:
        v = -v
    z = -np.cross(u, v)
    basis = np.column_stack((u, v, z))
    coords = points @ basis
    low, high = coords.min(0), coords.max(0)
    span = high - low
    require(np.all(span[:2] > 0.01), f"{name}: glass is too small")
    w, h = [max(3, math.ceil(size * 40) + 1) for size in span[:2]]
    require(w <= 255 and h <= 255, f"{name}: glass exceeds map limits")
    # Pixel centres span 0..size-1. Keep depth in metres relative to the pane.
    scale = np.array([(w - 1) / span[0], (h - 1) / span[1], 1.0])
    matrix = np.eye(4, dtype="<f4")
    matrix[:3, :3] = basis * scale
    matrix[3, :2] = -low[:2] * scale[:2]
    matrix[3, 2] = -(low[2] + high[2]) / 2
    return matrix, w, h, max(0.07, span[2] / 2 + 0.01)


def write(v, chassis, specs, levels, checks):
    windows = panes(chassis)
    require(windows and len(windows) <= 255, "Invalid window count")
    block = bytearray((12 + 8 * len(windows) + 15) & ~15)
    for i, (child, shape) in enumerate(windows):
        bone = chassis.ids[shape.bone]
        for groups in levels:
            keys = [k for k in groups if k[1] == bone and specs[k[0]][0] == GLASS]
            require(len(keys) == 1, f"{shape.bone}: expected one glass material in every LOD")
        (key,) = [k for k in levels[0] if k[1] == bone and specs[k[0]][0] == GLASS]
        indices = [
            j
            for j, (level, shader, owner, *_) in enumerate(checks)
            if level == 0 and (shader, owner) == key
        ]
        require(
            len(indices) == 1 and indices[0] < 255,
            f"{shape.bone}: glass must fit in the first model",
        )
        xyz = np.concatenate(levels[0][key])[:, :, :3].reshape(-1, 3)
        matrix, w, h, depth = projection(xyz, shape.bone)
        uv = xyz @ matrix[:3, :2] + matrix[3, :2] + 0.5
        mask = maps.mask_from_triangles(uv.reshape(-1, 3, 2), w, h)
        require(mask.any(), f"{shape.bone}: empty pane projection")
        encoded = maps.encode(mask)
        require(len(encoded) <= 65535, "Oversized glass payload")
        struct.pack_into("<II", block, 12 + 8 * i, child, len(block))
        # The depth margins and final scalar are estimates. No stock mask,
        # transform or model record is needed to author the pane.
        block.extend(matrix.tobytes())
        block.extend(
            struct.pack(
                "<4s4HI8x2fIf8x",
                b"CWGV",
                child,
                indices[0],
                w,
                h,
                len(encoded),
                -depth,
                depth + 0.02,
                0x20000,
                8.0,
            )
        )
        block.extend(encoded)
        block.extend(bytes(-len(block) % 16))
    struct.pack_into("<4sHHI", block, 0, b"HWGV", HEADER, len(windows), len(block))
    require(not any(v[240:248]), "Unexpected existing window table")
    link(v, 240, alloc(v, block))


def verify(r, chassis, damage_shaders=()):
    """Check links in the serialized resource, including actual vertex owners."""
    p, u = r.ptr, r.u
    windows = panes(chassis)
    at = p(240)
    require(
        at + 12 <= r.end and r.data[at : at + 4] == b"HWGV" and u(at + 4, "H") == HEADER,
        "Invalid window header",
    )
    count = u(at + 6, "H")
    size = u(at + 8)
    require(
        count == len(windows) > 0 and 12 + 8 * count <= size <= r.end - at,
        "Invalid window directory",
    )
    check_span(r.end, at, size)
    draw = p(24)
    model = p(p(p(draw + 80)))
    shaders = shader_addresses(r)
    geometries = r.pointers(model + 8, u(model + 54, "H"))
    offset = (12 + 8 * count + 15) & ~15
    report = []
    for i, (child, shape) in enumerate(windows):
        require(
            u(at + 12 + 8 * i) == child
            and u(at + 16 + 8 * i) == offset
            and offset + HEADER <= size,
            "Invalid window record span",
        )
        b = at + offset
        magic, owner, index, w, h, n = struct.unpack_from("<4s4HI", r.data, b + 64)
        require(
            magic == b"CWGV" and owner == child and index < len(geometries),
            "Invalid window geometry reference",
        )
        require(0 < n <= size - offset - HEADER and u(b + 96) == 0x20000, "Invalid window payload")
        part = p(40) + 80 * child
        group = p(32) + 112 * u(part + 72, "H")
        bone = chassis.ids[shape.bone]
        bound = p(part + 48)
        contact = vehicle_box_mesh.material(r, bound) if shape.triangle_box else u(bound + 76)
        require(
            u(group + 16, "H") == bone and u(bound + 16, "B") == shape.bound_kind
            and contact == (0x84000000 | shape.surface_id),
            "Incorrect glass collider binding",
        )
        slot = u(p(model + 32) + 2 * index, "H")
        require(slot < len(shaders) and u(shaders[slot]) == GLASS, "Wrong glass shader")
        points, faces, streams = r.mesh(geometries[index])
        if slot in damage_shaders:
            from . import vehicle_window_colors

            vehicle_window_colors.verify(points, faces, streams, shape.bone)
        require(np.all(streams[20][:, 0] == bone), "Wrong glass vertex owner")
        matrix = r.array(b, "f", 16).reshape(4, 4)
        xyz = points @ matrix[:3, :3] + matrix[3, :3]
        require(
            np.isfinite(matrix).all()
            and np.all(xyz[:, :2] >= -0.02)
            and np.all(xyz[:, :2] <= [w - 0.98, h - 0.98])
            and np.all(xyz[:, 2] >= u(b + 88, "f"))
            and np.all(xyz[:, 2] <= u(b + 92, "f")),
            "Glass vertices outside pane projection",
        )
        mask = maps.decode(r.data[b + HEADER : b + HEADER + n], w, h)
        require(mask.any(), "Empty glass mask")
        report.append(
            dict(bone=shape.bone, child=child, geometry=index, width=w, height=h, bytes=n)
        )
        offset += (HEADER + n + 15) & ~15
        require(
            offset <= size and not any(r.data[b + HEADER + n : at + offset]),
            "Invalid window alignment",
        )
    require(offset == size, "Window table length mismatch")
    return report

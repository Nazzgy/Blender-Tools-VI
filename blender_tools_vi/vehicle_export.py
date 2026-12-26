"""Export the four editable levels to a fresh, validated loose vehicle package."""

from collections import defaultdict
import hashlib
from pathlib import Path
import tempfile
import bpy
import numpy as np

from . import shader_plan as sp, vehicle_writer as writer
from .vehicle_writer import require


def fetch(items, prop, width, dtype="f"):
    a = np.empty(len(items) * width, dtype=dtype)
    items.foreach_get(prop, a)
    return a.reshape(-1, width)


def layer_objects(settings, level):
    group = getattr(settings, level.lower())
    if group is None:
        group = bpy.data.collections.get(settings.prefix + " | " + level)
    require(group is not None, f"Choose a {level} collection")
    objects = [ob for ob in group.all_objects if ob.type == "MESH"]
    require(objects, f"No meshes in {group.name}")
    return objects


def bone_id(obj, bones):
    explicit = obj.btvi_joint or obj.get("btvi_bone")
    name = explicit or obj.get("part", "bodyshell")
    if not explicit and name == "chassis":
        name = "bodyshell"
    if name not in bones and not explicit and not name.startswith("wheel_"):
        name = "bodyshell"
    require(name in bones, f"{obj.name}: missing rigid bone {name}")
    return bones[name]


def corners(obj, offset, wheel_frame=None):
    mesh = obj.data
    matrix = np.array(obj.matrix_world)
    require(np.linalg.det(matrix[:3, :3]) > 1e-10, f"{obj.name}: apply negative or zero scale")
    points = fetch(mesh.vertices, "co", 3).astype(float) @ matrix[:3, :3].T + matrix[:3, 3] + offset
    normals = fetch(mesh.corner_normals, "vector", 3).astype(float) @ np.linalg.inv(matrix[:3, :3])
    if wheel_frame is not None:
        # A half turn around the joint's local vertical keeps winding and UVs.
        center = wheel_frame[:3, 3]
        axis = wheel_frame[:3, 2]
        turn = 2 * np.outer(axis, axis) - np.eye(3)
        points = (points - center) @ turn.T + center
        normals = normals @ turn.T
    normals /= np.maximum(1e-12, np.linalg.norm(normals, axis=1, keepdims=True))
    loops = fetch(mesh.loop_triangles, "loops", 3, "i")
    ids = fetch(mesh.loops, "vertex_index", 1, "i").ravel()
    materials = fetch(mesh.loop_triangles, "material_index", 1, "i").ravel()
    for i in np.unique(materials):
        yield int(i), loops[materials == i], ids, points, normals


def streams(plan, obj, loops, ids, points, normals):
    mesh = obj.data
    index, scale, bias = plan.uv
    if mesh.uv_layers:
        uv = fetch(mesh.uv_layers[index].data, "uv", 2)[loops] * scale + bias
    else:
        uv = np.zeros((*loops.shape, 2))
    uv[:, :, 1] = 1 - uv[:, :, 1]
    result = np.empty((*loops.shape, 20), dtype="<f8")
    result[:, :, :3] = points[ids[loops]]
    result[:, :, 3:6] = normals[loops]
    result[:, :, 6:8] = uv
    colors = result[:, :, 8:]
    colors[:] = 255
    if plan.attribute is not None:
        a = (
            mesh.color_attributes.get(plan.attribute)
            if plan.attribute
            else mesh.color_attributes.active_color
        )
        if a:
            src = fetch(a.data, "color", 4)
            colors[:, :, :4] = np.rint(src[loops if a.domain == "CORNER" else ids[loops]] * 255).clip(
                0, 255
            )
    if "2lyr" in sp.PRESETS[plan.preset][1]:
        colors[:] = (30, 1, 1, plan.mat.btvi_surface.part_id, 0, 128, 128, 63, 0, 0, 0, 0)
    elif plan.preset == "GLASS":
        colors[:] = (94, 13, 255, 255, 255, 255, 0, 1, 43, 255, 255, 0)
    return result


def collect(settings, levels, bones, validate_only=False, wheel_frames=None, window_bones=()):
    groups, plans, indices, info = [], [], {}, {}
    for level in levels:
        count = 0
        batch = defaultdict(list)
        glass = defaultdict(set)
        for obj in layer_objects(settings, level):
            bone = bone_id(obj, bones)
            require(not obj.data.is_editmode, f"Exit Edit Mode on {obj.name}")
            frame = wheel_frames.get(bone) if wheel_frames else None
            for i, loops, ids, pts, normals in corners(obj, np.array(settings.offset), frame):
                mat = obj.material_slots[i].material if i < len(obj.material_slots) else None
                require(mat is not None, f"{obj.name}: empty material slot {i}")
                try:
                    plan = sp.plan(mat, obj.data)
                except (ValueError, TypeError, IndexError) as e:
                    raise ValueError(f"{obj.name} / {mat.name}: {e}") from e
                if mat not in indices:
                    indices[mat] = len(plans)
                    plans.append(plan)
                if bone in window_bones and plan.preset == "GLASS":
                    glass[bone].add(indices[mat])
                if not validate_only:
                    triangles = streams(plan, obj, loops, ids, pts, normals)
                    if bone in window_bones and plan.preset == "GLASS" and mat.btvi_surface.shared_damage:
                        from .vehicle_window_colors import apply

                        apply(triangles, window_bones[bone])
                    batch[indices[mat], bone].append(triangles)
                count += len(loops)
        require(count > 0, f"Empty level {level}")
        for owner in window_bones:
            require(len(glass[owner]) == 1, f"{level}: expected one glass material on {window_bones[owner]}")
        groups.append(batch)
        info[level] = count
    return groups, plans, info


def paths(settings):
    require(settings.output, "Choose a new export folder")
    if settings.template_free:
        require(settings.authored, "Enable the authored rig and collision for template-free export")
        src = None
    else:
        require(settings.source, "Select the template folder")
        src = Path(bpy.path.abspath(settings.source)).resolve(strict=True)
    dst = Path(bpy.path.abspath(settings.output)).resolve()
    writer.check_target(src, dst, settings.stem)
    return src, dst


def scene_grid(settings, chassis, collections):
    """Fit once to the complete body. Never choose a different cage per LOD."""
    from .vehicle_damage import Grid

    boxes = []
    panels = defaultdict(list)
    for collection in collections:
        for obj in collection:
            owner = chassis.joints[bone_id(obj, chassis.ids)].name
            panel = owner.removesuffix("_mesh") if settings.panel_deformation else None
            body = owner in Grid.body_names or (chassis.window_maps and owner in ("windscreen", "windscreen_r"))
            if not body and panel not in ("bonnet", "boot"):
                continue
            matrix = np.asarray(obj.matrix_world)
            xyz = fetch(obj.data.vertices, "co", 3) @ matrix[:3, :3].T + matrix[:3, 3]
            require(len(xyz), f"Empty body mesh {obj.name}")
            bounds = np.stack([xyz.min(0), xyz.max(0)]) + np.asarray(settings.offset)
            if body:
                boxes.append(bounds)
            else:
                panels[panel].append(bounds)
    require(boxes, "Assign a body mesh to bodyshell or chassis for deformation")
    require(panels or not settings.panel_deformation, "Assign a bonnet or boot mesh for panel deformation")
    return Grid(chassis, writer.union(boxes), {k: writer.union(v) for k, v in panels.items()})


def run(settings, validate_only=False):
    require(bpy.context.mode == "OBJECT", "Switch to Object Mode")
    require(bpy.context.scene.unit_settings.scale_length == 1, "Use a one-metre unit scale")
    src, dst = paths(settings)
    armature = settings.armature if settings.authored else None
    if armature is None or armature.data.pose_position == "REST":
        return _export_rest(settings, validate_only, src, dst)
    # Bone-parented collision objects follow the visible pose. Evaluate them
    # in the same rest frame as the mesh and restore the user's pose on error.
    data = armature.data
    saved = data.pose_position
    try:
        data.pose_position = "REST"
        bpy.context.view_layer.update()
        return _export_rest(settings, validate_only, src, dst)
    finally:
        data.pose_position = saved
        bpy.context.view_layer.update()


def _export_rest(settings, validate_only, src, dst):
    stem = settings.stem
    files = [stem + x for x, _ in writer.BODIES]
    if src is not None:
        source_id = settings.template_id or stem
        writer.check_id(source_id)
        for suffix, _ in writer.BODIES:
            f = source_id + suffix
            require((src / f).is_file() and (src / f).resolve().parent == src, f"Missing template file {f}")
        high = writer.read_resource((src / (source_id + "_hi.zft")).read_bytes())
        template_bones = [b[0] for b in high.skeleton(high.ptr(24))]
    chassis = None
    if settings.authored:
        from .rig_ui import capture

        bpy.context.view_layer.update()
        chassis = capture(settings)
    bones = list(chassis.ids) if chassis else template_bones
    require("bodyshell" in bones, "Missing bodyshell bone")
    report = dict(
        model=stem,
        template_free=src is None,
        levels={},
        files={},
        materials={},
        textures={},
        notes=[
            "Authored rest skeleton and collision."
            if chassis
            else "Template skeleton and physics retained.",
            "No game or archive files were installed.",
        ],
    )
    wheel_frames = {}
    if src is None and settings.turn_right_wheels:
        from .rig_layouts import WHEELS

        wheel_frames = {
            i: joint.world for i, joint in enumerate(chassis.joints)
            if joint.name in WHEELS and joint.name.startswith("wheel_r")
        }
        require(wheel_frames, "Turn right wheel meshes requires right wheel joints")
        report["turned_wheel_joints"] = [bones[i] for i in wheel_frames]
    window_bones = {}
    if chassis and chassis.window_maps:
        from . import vehicle_windows

        window_bones = {chassis.ids[c.bone]: c.bone for _, c in vehicle_windows.panes(chassis)}
        report["notes"].append("Experimental window masks use the visible pane shapes in each fragment.")
    grid = None
    collections = [layer_objects(settings, x) for x in ("High", "Mid", "Low", "Base")]
    if chassis:
        from .vehicle_clearance import audit

        require(
            not set(sum(collections, [])).intersection(settings.bounds.all_objects),
            "Keep collision objects outside render collections",
        )
        report["bones"] = bones
        report["collision"] = [
            dict(name=c.name, bone=c.bone, mass=c.mass, kind=c.bound_kind, surface=c.surface, surface_id=c.surface_id)
            for c in chassis.shapes
        ]
        report["wheel_clearance"] = audit(chassis)
        if settings.check_wheel_travel:
            from .vehicle_travel import sweep

            report["wheel_travel"] = dict(
                steer_limit_deg=float(np.degrees(settings.steer_limit)),
                compression_m=settings.bump_travel,
                droop_m=settings.droop_travel,
                wheels=sweep(chassis, settings.steer_limit, settings.bump_travel, settings.droop_travel),
            )
            report["notes"].append(
                "Wheel travel checks front steering and vertical displacement against other owners' boxes. "
                "The test limits belong to this scene and do not set handling or suspension in the game."
            )
    if src is None:
        report["notes"].append(
            "Experimental offline export. GPU rendering, suspension and gameplay are unverified."
        )
        if settings.damage_grid:
            grid = scene_grid(settings, chassis, collections)
            report["damage_grid"] = grid.describe(chassis)
            if grid.panels:
                report["notes"].append(
                    "The Base cage drives body vertices and paired hinge grids for "
                    + ", ".join(panel.name for panel in grid.panels) + ". Wheels remain rigid."
                )
            else:
                report["notes"].append(
                    "The single Base cage drives body vertices only. Movable panels and wheels remain rigid."
                )
            report["notes"].append(
                "Impact response, distance samples and solver tuning are experimental."
            )
    require(len(set(sum(collections, []))) == sum(map(len, collections)), "LOD collections overlap")
    with tempfile.TemporaryDirectory(prefix=".btvi-", dir=dst.parent) as temp:
        stage = Path(temp)
        for suffix, levels in writer.BODIES:
            f = stem + suffix
            template = r = None
            label = stem + suffix[:-4]
            if src is not None:
                template = (src / (source_id + suffix)).read_bytes()
                r = writer.read_resource(template)
                require(
                    [b[0] for b in r.skeleton(r.ptr(24))] == template_bones, f"{f}: inconsistent skeleton"
                )
                labels = (source_id + suffix[:-4], label)
                writer.identity(r, labels[0])
            groups, plans, counts = collect(
                settings, levels, {b: i for i, b in enumerate(bones)}, validate_only, wheel_frames, window_bones
            )
            report["levels"].update(counts)
            report["materials"][f] = []
            damage_shaders = set()
            available = (
                None if src is None else {**writer.shader_sources(high), **writer.shader_sources(r)}
            )
            for i, plan in enumerate(plans):
                _, effect, bucket = sp.PRESETS[plan.preset]
                key = (sp.joaat(effect), bucket)
                if plan.mat.btvi_surface.shared_damage:
                    require(src is None and plan.preset in {"BODY", "GLASS"},
                            f"{plan.mat.name}: shared damage textures require template-free Body or Window glass")
                    damage_shaders.add(i)
                    report.setdefault("shared_damage", {}).setdefault(f, []).append(i)
                require(
                    available is None
                    or key in available
                    or (effect == "standard_vehicle" and (key[0], 3) in available),
                    f"{f}: missing {effect} in template",
                )
                report["materials"][f].append(
                    dict(
                        slot=i,
                        material=plan.mat.name,
                        effect=effect,
                        bucket=bucket,
                        constants=plan.values,
                        images={
                            k: [n.image.name for n in nodes]
                            for k, nodes in plan.image_nodes.items()
                            if nodes
                        },
                    )
                )
            if validate_only:
                continue
            limit = (4096, settings.mid_limit, settings.base_limit)[
                ("_hi.zft", "_mid.zft", ".zft").index(suffix)
            ]
            pool = sp.ImagePool(stem, limit)
            specs = []
            for plan, row in zip(plans, report["materials"][f]):
                try:
                    spec = plan.compile(pool)
                except (ValueError, IndexError, TypeError) as e:
                    raise ValueError(f"{plan.mat.name}: {e}") from e
                specs.append(spec)
                row["embedded"] = {k: spec[2][sp.joaat(k)] for k in plan.maps}
            report["textures"][f] = {
                k: dict(width=a, height=b, format=c, mips=d, bytes=len(raw))
                for k, (a, b, c, d, raw) in pool.encoded.items()
            }
            if src is None:
                blob, checks = writer.build_fresh(stem, suffix, specs, pool.encoded, groups, chassis, grid,
                                                  damage_shaders=damage_shaders)
            else:
                blob, checks = writer.build(template, high, specs, pool.encoded, groups, labels, chassis)
            (stage / f).write_bytes(blob)
            del blob
            result = writer.read_resource((stage / f).read_bytes())
            writer.identity(result, label)
            if damage_shaders:
                from .vehicle_surfaces import verify_damage

                verify_damage(result, damage_shaders)
            if chassis:
                chassis.verify(result, grid if suffix == ".zft" else None)
                if chassis.window_maps:
                    report.setdefault("windows", {})[f] = vehicle_windows.verify(result, chassis, damage_shaders)
            stats = {} if grid is not None else None
            total = writer.verify(result, specs, pool.encoded, groups, checks, grid, stats)
            if stats is not None:
                report["damage_grid"].setdefault("files", {})[f] = stats
            require(total == sum(counts.values()), "Lost triangles")
            print(
                "BTVI verified",
                f,
                total,
                "triangles",
                len(plans),
                "shaders",
                len(pool.encoded),
                "textures",
                flush=True,
            )
            del groups, result, pool, template, r
        if not validate_only:
            require({p.name for p in stage.iterdir()} == set(files), "Unexpected export contents")
            for f in files:
                data = (stage / f).read_bytes()
                report["files"][f] = dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
            require(not dst.exists(), "Output folder already exists")
            stage.rename(dst)
    return report

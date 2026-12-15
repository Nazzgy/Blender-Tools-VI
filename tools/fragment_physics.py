"""Audit vehicle fragment physics without mutating the scene or game installation."""
import argparse
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from blender_tools_vi import archive, profiles, vehicle
from tools.vehicle_reference import assets, mounts


def half_open(start, end, size):
    if not 0 <= start <= end <= size:
        raise ValueError(f"Child range [{start}, {end}) outside {size} records")
    return range(start, end)


def triples(model, pos):
    return struct.unpack_from("<3f", model.data, pos)


def hull_grid(db, model=None):
    """Test the XY lattice hypothesis independently of the fragment collision."""
    header, _ = next(db.rows(0xA8AA3845))
    step, _, width, height, x, y, _ = struct.unpack_from("<ffIIfff", db.data, header)
    _, length, offset = next(row for row in db.regions if row[0] == 0x14)
    if not 0 < width * height <= 1_000_000 or width * height * 4 != length:
        raise ValueError("Hull index count does not equal grid area")
    points = [triples(db, pos) for pos, _ in db.rows(0xC33A3557)]
    indices = struct.unpack_from(f"<{width*height}i", db.data, offset)
    used = [idx for idx in indices if idx != -1]
    if sorted(used) != list(range(len(points))):
        raise ValueError("Non-bijective grid indices")
    errors = [math.hypot(points[k][0] - x - (i % width) * step,
                         points[k][1] - y - (i // width) * step)
              for i, k in enumerate(indices) if k != -1]
    directions = [math.dist(triples(db, p+16), (0,0,0)) for p,_ in db.rows(0x504D1013)]
    result = dict(width=width, height=height, step=step, occupied=len(used),
                  max_xy_error=max(errors, default=0), vectors=len(directions),
                  nonunit_vectors=sum(abs(v-1)>1e-4 for v in directions))
    if model is not None:
        result["surface_test"] = compare_surfaces(model, points)
    return result


def compare_surfaces(model, points):
    """Compare unsigned vertical offsets from the first type-4 hit on either side."""
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector
    from statistics import median
    import numpy as np

    root = model.ptr(model.ptr(16) + 32)
    table, transforms = model.ptr(root + 112), model.ptr(root + 120)
    vertices, triangles = [], []
    for i in range(model.u(root + 152, "H")):
        bound = model.ptr(table + 8*i)
        if model.u(bound+16, "B") != 4:
            continue
        xform = transforms + 64*i
        basis = np.array([triples(model, xform + 16*j) for j in range(3)])
        xyz, indices, _ = geometry_arrays(model, bound)
        triangles.extend((indices.astype(int) + len(vertices)).tolist())
        vertices.extend((xyz @ basis + triples(model, xform+48)).tolist())
    tree = BVHTree.FromPolygons(vertices, triangles, all_triangles=True)
    result = {}
    for label, direction in (("lower",1), ("upper",-1)):
        start = (min if direction == 1 else max)(v[2] for v in vertices) - direction
        errors = []
        for x,y,z in points:
            hit = tree.ray_cast(Vector((x,y,start)), Vector((0,0,direction)))[0]
            if hit is not None:
                errors.append(abs(z-hit.z))
        result[label] = dict(hits=len(errors), within_005=sum(v < 0.05 for v in errors),
                             median=median(errors) if errors else None)
    return result


def geometry_only(report):
    return [({k:v for k,v in c.get("bound",{}).items() if k not in
              ("assignment_digest","material_digest")}, c.get("world_origin")) for c in report["children"]]


def hull_line(name, grid):
    """Derive a Markdown example row from the measurements without retyping counts."""
    return (f"| {name} | {grid['width']} × {grid['height']} | {grid['occupied']} | "
            f"{grid['step']:.6f} | {grid['vectors']} |")


def limits(model, drawable, names):
    output = {"rotation": [], "translation": []}
    if not model.u(drawable + 0x90, "Q"):
        return output
    base = model.ptr(drawable + 0x90)
    for label, field in (("rotation", 0x28), ("translation", 0x38)):
        n = model.u(base + field, "H")
        if not n:
            continue
        start = model.ptr(base + field + 8)
        if start + n * 48 > model.end:
            raise ValueError("Joint records exceed the virtual block")
        for i in range(n):
            pos = start + i * 48
            key = model.u(pos + 32)
            low, high = triples(model, pos), triples(model, pos + 16)
            if not all(math.isfinite(x) for x in low + high):
                raise ValueError("Non-finite joint field")
            output[label].append(dict(name=names.get(key), key=f"{key:08x}", low=low, high=high))
    return output


def geometry_arrays(model, bound):
    import numpy as np
    nv, npoly = struct.unpack_from("<II",model.data,bound+208)
    if nv > 1000000 or npoly > 1000000:
        raise ValueError("Unexpected bound counts")
    raw = model.array(model.ptr(bound+176), "<i2", nv*3).reshape(nv,3)
    xyz = raw * np.asarray(triples(model,bound+144)) + triples(model,bound+160)
    poly = model.array(model.ptr(bound+136), "u1", npoly*16).reshape(npoly,16)
    triangles = poly[poly[:,3] == 0,4:10].copy().view("<u2") & 0x7fff
    digest = hashlib.sha256(raw.tobytes()+poly.tobytes()+model.data[bound+144:bound+176])
    return xyz, triangles, digest.hexdigest()


def shape(model, bound):
    """Check only the geometry we can read. Keep unknown primitive types visible."""
    import numpy as np
    kind = model.u(bound + 16, "B")
    lo, hi = triples(model, bound+48), triples(model, bound+32)
    result = dict(kind=kind, minimum=lo, maximum=hi, margin=model.u(bound+44, "f"))
    if kind not in (4, 5):
        return result
    nv, npoly = struct.unpack_from("<II", model.data, bound + 208)
    if nv > 1000000 or npoly > 1000000:
        raise ValueError("Unexpected bound counts")
    result.update(vertices=nv, polygons=npoly)
    if not (nv and npoly):
        return result
    xyz, triangles, digest = geometry_arrays(model, bound)
    types = model.data[model.ptr(bound+136)+3:model.ptr(bound+136)+npoly*16:16]
    result.update(polygon_types=dict(Counter(types)),
                  invalid_triangle_indices=int((triangles >= nv).sum()),
                  outside_aabb=int(np.any((xyz < np.array(lo)-0.0001) |
                                          (xyz > np.array(hi)+0.0001),axis=1).sum()))
    result["geometry_digest"] = digest
    materials = model.u(bound+288, "B")
    if materials and model.u(bound+280,"Q"):
        assignment = model.array(model.ptr(bound+280), "u1", npoly)
        result["assignment_digest"] = hashlib.sha256(assignment.tobytes()).hexdigest()
        if model.u(bound+240, "Q"):
            table = model.array(model.ptr(bound+240), "u1", materials * 8)
            result["material_digest"] = hashlib.sha256(table.tobytes()).hexdigest()
            result["material_records"] = [row.tobytes().hex() for row in table.reshape(-1, 8)]
        result["material_slots"] = materials
        result["invalid_material_indices"] = int((assignment >= materials).sum())
        result["slots_used"] = dict(Counter(map(int,assignment)))
    return result


def inspect(model):
    from mathutils import Matrix, Vector, Quaternion
    p, u = model.ptr, model.u
    arch = p(16)
    composite = p(arch + 32)
    if u(composite+16,"B") != 6:
        raise ValueError("Unexpected root bound")
    group_table, child_table = p(32), p(40)
    ng, nc = struct.unpack_from("<HH", model.data, 52)
    nb = u(composite+152, "H")
    arrays, transforms = p(composite+112), p(composite+120)
    if group_table+112*ng > model.end or child_table+80*nc > model.end:
        raise ValueError("Fragment tables exceed the virtual block")
    drawable = p(24)
    bones = model.skeleton(drawable)
    names = {profiles.joaat(b[0]): b[0] for b in bones}
    bone_space = []
    for _, parent, t, (x,y,z,w), scale in bones:
        matrix = Matrix.LocRotScale(Vector(t),Quaternion((w,x,y,z)),Vector(scale))
        bone_space.append(bone_space[parent] @ matrix if parent>=0 else matrix)
    groups, children, errors = [], [], Counter()
    for i in range(ng):
        pos = group_table + 112*i
        key = u(pos+8)
        bone, _, first, parent, count, begin, end, end2, end3 = struct.unpack_from("<9H",model.data,pos+16)
        name = names.get(key)
        if bone >= len(bones) or not name or bones[bone][0] != name:
            errors["bone_mismatch"] += 1
        if not end==end2==end3:
            errors["different_end_markers"] += 1
        groups.append(dict(name=name, bone=bone, parent=parent, first_group=first,
                           subgroup_count=count, begin=begin, end=end,
                           flags=f"{u(pos,'Q'):016x}", tuning=model.data[pos+40:pos+112].hex()))
    for i, g in enumerate(groups):
        direct = [j for j, sub in enumerate(groups) if sub["parent"] == i]
        if direct != list(range(g["first_group"], g["first_group"]+g["subgroup_count"])):
            errors["subgroup_range"] += 1
    for i in range(nc):
        pos = child_table + 80*i
        owner, index = struct.unpack_from("<HH",model.data,pos+72)
        mass = u(pos+44,"f")
        record = dict(row=i, group=owner, index=index, mass=mass)
        children.append(record)
        if index == 0xffff:
            continue
        if index >= nb or owner >= ng:
            errors["invalid_child"] += 1
            continue
        g = groups[owner]
        if i not in half_open(g["begin"],g["end"],nc):
            errors["child_range"] += 1
        if u(pos+48,"Q") != u(arrays+8*index,"Q"):
            errors["bound_pointer"] += 1
        if not u(arrays+8*index,"Q"):
            errors["empty_bound"] += 1
            continue
        bound = p(arrays+8*index)
        geom = shape(model,bound)
        transform = transforms + 64*index
        pivot = triples(model, transform + 48)
        # Ignore the non-coordinate fourth words. These can carry packed metadata.
        basis = [triples(model, transform+16*k) for k in range(3)]
        x,y,z,w = struct.unpack_from("<4f", model.data, pos)
        local = triples(model,pos+16)
        if g["bone"] < len(bones):
            predicted = bone_space[g["bone"]] @ Vector(local)
            if (predicted-Vector(pivot)).length > 0.001:
                errors["origin_difference"] += 1
            rotation = Quaternion((w,x,y,z))
            if abs(rotation.magnitude-1) > 1e-4:
                errors["nonunit_child_rotation"] += 1
            expected = bone_space[g["bone"]].to_3x3() @ rotation.to_matrix()
            delta = max(abs(expected[r][c]-basis[c][r]) for r in range(3) for c in range(3))
            if delta > 0.0001:
                errors["basis_difference"] += 1
        record.update(name=g["name"], bound=geom, world_origin=pivot, local_offset=local,
                      local_xyzw=(x,y,z,w), basis=basis)
    mass = u(arch+76,"f")
    total = math.fsum(c["mass"] for c in children if c["index"]!=0xffff)
    return dict(groups=groups, children=children, bounds=nb, mass=mass, sum_mass=total,
                inverse_mass=u(arch+92,"f"), centroid=triples(model,96),
                joints=limits(model,drawable,names), observations=dict(errors))


def summarize(cars):
    reports = [report for car in cars.values() for report in car.values()]
    children = [c for r in reports for c in r["children"]]
    shapes = [c["bound"] for c in children if "bound" in c]
    flags = Counter()
    polys = Counter()
    for r in reports:
        flags.update(r["observations"])
    for s in shapes:
        polys.update(s.get("polygon_types", {}))
    def identical(*fields):
        return sum(all(all(versions["_hi"][f] == r[f] for f in fields)
                       for r in versions.values()) for versions in cars.values())
    def joint_count(k):
        return sum(len(r["joints"][k]) for r in reports)
    def equal_geometry(m):
        return all(geometry_only(m["_hi"]) == geometry_only(r) for r in m.values())
    def equal_bounds(m):
        return all([c.get("bound") for c in r["children"]] ==
                   [c.get("bound") for c in m["_hi"]["children"]] for r in m.values())
    return dict(cars=len(cars), fragments=len(reports),
                groups=sum(len(r["groups"]) for r in reports),
                children=len(children), spares=sum(c["index"]==65535 for c in children),
                bound_types=dict(Counter(s["kind"] for s in shapes)), polygon_types=dict(polys),
                invalid_indices=sum(s.get("invalid_triangle_indices",0) for s in shapes),
                invalid_materials=sum(s.get("invalid_material_indices",0) for s in shapes),
                vertices_outside=sum(s.get("outside_aabb",0) for s in shapes),
                mass_matches=sum(math.isclose(r["mass"],r["sum_mass"],rel_tol=1e-5,abs_tol=1e-4)
                                 for r in reports),
                reciprocal_mass=sum(math.isclose(r["mass"]*r["inverse_mass"],1,abs_tol=1e-5)
                                    for r in reports),
                same_groups=identical("groups"), same_children=identical("children"),
                same_shape_and_origin=sum(equal_geometry(m) for m in cars.values()),
                same_bounds_including_materials=sum(equal_bounds(m) for m in cars.values()),
                same_mass=identical("mass"), same_centroid=identical("centroid"),
                high_mid_equal=sum(m["_hi"] == m["_mid"] for m in cars.values()),
                differing_base=sorted(name for name, m in cars.items() if m["base"]!=m["_hi"]),
                same_joints=identical("joints"), rotation_records=joint_count("rotation"),
                translation_records=joint_count("translation"),
                unresolved_joints=sum(not j["name"] for r in reports
                                      for joint in r["joints"].values() for j in joint),
                observations=dict(flags))


def main():
    from blender_tools_vi.geometry import Resource
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", default=os.environ.get("BTVI_TEST_GAME"))
    parser.add_argument("--models", nargs="+", default=["picador","banshee","baller2"])
    parser.add_argument("--all-cars",action="store_true")
    parser.add_argument("--out",type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])
    if not args.game:
        parser.error("Provide --game or BTVI_TEST_GAME")
    root = Path(args.game).resolve()
    lib = archive.library(root)
    results, hulls = {}, {}
    requested = set(map(str.lower, args.models))
    for name, location in assets(lib, mounts(lib), lib.vehicles()):
        if not args.all_cars and name not in requested:
            continue
        results[name] = {}
        for suffix in ("_hi","_mid",""):
            try:
                model = Resource(*lib.read(location,name+suffix,"zft"))
                results[name][suffix or "base"] = inspect(model)
                if suffix == "_hi":
                    try:
                        hulls[name] = hull_grid(vehicle.load(lib,name+"/hullinfo"), model)
                    except (KeyError, ValueError, StopIteration, struct.error) as exc:
                        hulls[name] = {"unverified": str(exc) or "missing region"}
            except Exception as exc:
                raise RuntimeError(f"Unable to read physics of {name}{suffix}") from exc
    if not results or (not args.all_cars and requested-set(results)):
        raise ValueError(f"Missing car(s): {sorted(requested-set(results))}")
    stats = summarize(results)
    stats["validated_hulls"] = sum(h.get("max_xy_error",1) < 1e-4 for h in hulls.values())
    valid = [h for h in hulls.values() if "max_xy_error" in h]
    stats["occupied_cells"] = sum(h["occupied"] for h in valid)
    stats["direction_vectors"] = sum(h["vectors"] for h in valid)
    stats["nonunit_vectors"] = sum(h["nonunit_vectors"] for h in valid)
    stats["max_xy_error"] = max((h["max_xy_error"] for h in valid), default=None)
    stats["smaller_lower_median"] = sum(
        h["surface_test"]["lower"]["median"] < h["surface_test"]["upper"]["median"]
        for h in valid if all(s["hits"] for s in h["surface_test"].values()))
    for side in ("lower", "upper"):
        for key in ("hits", "within_005"):
            stats[f"{side}_{key}"] = sum(h["surface_test"][side][key] for h in valid)
    print(json.dumps(stats))
    if args.out:
        dest = args.out.resolve()
        if dest.suffix.lower()!=".json" or dest.is_relative_to(root):
            raise ValueError("Choose a new JSON path outside the game folder")
        dest.parent.mkdir(parents=True,exist_ok=True)
        with dest.open("x", encoding="utf-8") as file:
            json.dump(dict(summary=stats, cars=results, hulls=hulls),file,allow_nan=False)
        print("Wrote",dest)


if __name__ == "__main__":
    main()

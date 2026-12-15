"""Read-only GTA VI donor audit. Run in Blender's Python, outside any open scene."""
import argparse
import csv
from collections import Counter
import json
import os
from pathlib import Path
import struct
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from blender_tools_vi import archive, profiles, vehicle

BODY = ("_hi", "_mid", "")
META = ("vehicleinfo", "vehicleinfostr", "handlinginfo", "hullinfo", "lights")


def priority_list(blob):
    """Locate a bounded PSIN array by its descriptor, not by a fixed byte offset."""
    if blob[:4] != b"PSIN":
        raise ValueError("Expected vehiclecontent PSIN")
    end = int.from_bytes(blob[4:8], "big")
    if end > len(blob):
        raise ValueError("Truncated PSIN")
    pos = blob.index(struct.pack("<I", profiles.joaat("priority_1")), 8, end)
    count, capacity, ref = struct.unpack_from("<IIQ", blob, pos + 8)
    region = ref & 0xFFFFF
    if not 0 < region <= 256 or 8 + region * 16 > pos or not 0 < count <= capacity <= 65536:
        raise ValueError("Invalid vehicle list header")
    # PSIN places its 16-byte region descriptors immediately after the section header.
    sizes = [struct.unpack_from("<II", blob, 8 + 16 * i) for i in range(region)]
    if sizes[-1][0] != 0x4A or sizes[-1][1] < count * 4:
        raise ValueError("Unexpected vehicle hash region")
    # This array is the final PSIN region on the measured layout.
    start = end - ((sizes[-1][1] + 15) & ~15) + (ref >> 20)
    if start < pos + 24 or start + count * 4 > end:
        raise ValueError("Vehicle name list out of range")
    return struct.unpack_from(f"<{count}I", blob, start)


def mounts(lib):
    item = lib.read("common.rpf", 0xCF77D2A1AB6A84B1, "")[0]
    doc = ET.fromstring(item)
    if doc.findtext("id") != "core_vehicle":
        raise ValueError("Unexpected mount definition")
    rows = []
    for entry in doc.findall("fileList/Item"):
        path = entry.findtext("filename").removeprefix("$(target)/")
        container = path.split("/")[0] + ".rpf"
        key = archive.name64(path.removesuffix(".rpf"))
        present = any(e.kind == "rpf" and e.key == key for e in lib.entries(container))
        rows.append((container + "/" + path, entry.findtext("flags"), present))
    return rows


def assets(lib, mounts_found, vehicles):
    for path, _, present in mounts_found:
        if present and "/vehicles_cars_" in path:
            hashes = {e.key for e in lib.entries(path) if e.kind == "zft"}
            for stem in sorted(vehicles):
                if archive.name64(stem) in hashes:
                    yield stem, path


def by_name(db, record, field, target, fmt="I"):
    return sum(field in fields and db.val(p + fields[field], fmt) == target
               for p, fields in db.rows(record))


def bindings(lib, name):
    key, joaat = archive.name64(name), profiles.joaat(name)
    info = vehicle.load(lib, name + "/vehicleinfo")
    checks = {
        "definition_32": by_name(info, 0xE59AA857, 0xEC41BD9C, joaat),
        "secondary_32": by_name(info, 0xE59AA857, 0x120E5836, joaat),
        "definition_64": by_name(info, 0x78814510, 0x9629979A, key, "Q"),
        "elements_64": by_name(info, 0x77F2B89E, 0x8605BF0E, key, "Q"),
        "variation_64": by_name(info, 0xFC1C7000, 0x9629979A, key, "Q"),
        "recipes_32": sum(1 for _ in vehicle.recipe_rows(info,name)),
    }
    for kind, record in (("vehicleinfostr", 0xF14244FD), ("handlinginfo", 0xB027D799),
                         ("hullinfo", 0x9DB7742E)):
        try:
            db = vehicle.load(lib, name + "/" + kind)
            checks[kind + "_64"] = by_name(db, record, 0xE6E17F14, key, "Q")
        except KeyError:
            checks[kind + "_64"] = None
    return checks


def recipe_links(lib, name, shared):
    """Report links to part records, not an assertion that the parts are fitted."""
    data = vehicle.load(lib, name + "/vehicleinfo")
    local = {data.val(p+fields[0xE6E17F14]) for p,fields in data.rows(0x0CAEF606)}
    recipes = []
    for pos, fields in vehicle.recipe_rows(data,name):
        parts = data.values(pos+fields[0xE89B8540])
        refs = set(parts)
        recipes.append(dict(
            id=f"{data.val(pos+fields[0xE6E17F14]):08x}",
            count=len(parts), distinct=len(refs), local=len(local & refs),
            shared_only=len((refs-local) & shared),
            unresolved=sorted(f"{key:08x}" for key in refs-local-shared),
        ))
    return recipes


def skeleton(res, off):
    from mathutils import Matrix, Quaternion, Vector
    rows = res.skeleton(off)
    if not rows:
        return []
    start = res.ptr(res.ptr(off + 24) + 40)
    bones, matrices = [], []
    for i, (name, parent, translation, rotation, scale) in enumerate(rows):
        x, y, z, w = rotation
        local = Matrix.LocRotScale(Vector(translation), Quaternion((w, x, y, z)), Vector(scale))
        if parent >= i:
            raise ValueError("Bone order does not match importer")
        world = matrices[parent] @ local if parent >= 0 else local
        matrices.append(world)
        tag = res.u(start + i * 80 + 74, "H")
        lookup = res.u(start + i * 80 + 28)
        bones.append(dict(index=i, name=name, parent=parent, tag=tag, name_hash=f"{lookup:08x}",
                          pivot=tuple(round(v, 6) for v in world.translation)))
    return bones


def level(res, off, slot, bones):
    import numpy as np
    chunks = []
    shaders = res.shaders(off)
    for index, (vertices, faces, streams) in res.parts(off, slot):
        if index >= len(shaders) or np.any(faces >= len(vertices)):
            raise ValueError("Invalid shader or vertex reference")
        shader, maps = shaders[index]
        used = set()
        for channel in (20, 21):
            if channel in streams:
                numbers = streams[channel]
                weights = streams.get(channel - 4)
                used.update(map(int, np.unique(numbers if weights is None else numbers[weights > 0])))
        chunks.append(dict(
            shader_index=index, shader=f"{shader:08x}", vertices=len(vertices),
            triangles=len(faces), channels=sorted(streams),
            texture_slots=[f"{h:08x}" for h in sorted(maps)],
            uv_sets=sum(k in streams for k in range(28, 32)),
            part_ids=sorted(map(int, np.unique(streams[24][:, 3]))) if 24 in streams else [],
            bounds=[vertices.min(0).tolist(), vertices.max(0).tolist()],
            bone_indices=sorted(used), unmapped_bones=[v for v in sorted(used) if v >= len(bones)]
        ))
    if not chunks:
        return None
    bounds = np.array([chunk["bounds"] for chunk in chunks])
    return dict(triangles=sum(m["triangles"] for m in chunks),
                vertices=sum(m["vertices"] for m in chunks),
                uv_histogram=dict(Counter(m["uv_sets"] for m in chunks)),
                dimensions=(bounds[:, 1].max(0) - bounds[:, 0].min(0)).round(5).tolist(),
                chunks=chunks)


def inspect(lib, name, path):
    from blender_tools_vi import geometry
    key = archive.name64(name)
    result = dict(name=name, path=path, model_key=f"{key:016x}",
                  joaat=f"{profiles.joaat(name):08x}", refs=bindings(lib, name))
    rigs, levels, groups = {}, {}, {}
    for suffix in BODY + ("_batchlod",):
        batch = suffix == "_batchlod"
        loc = "levels.rpf/" + archive.BATCH + ".rpf" if batch else path
        kind = "zdr" if batch else "zft"
        try:
            model = geometry.Resource(*lib.read(loc, name + suffix, kind))
        except KeyError:
            continue
        file = f"{name}{suffix}.{kind}"
        for n, off in enumerate(model.drawables()):
            bones = skeleton(model, off)
            if not batch:
                rigs[file] = bones
                group_hashes = {profiles.joaat(b["name"]): b["name"] for b in bones}
                start = model.ptr(32)
                groups[file] = [group_hashes.get(model.u(start + i * 112 + 8), "?")
                                for i in range(model.u(52, "H"))]
            for slot in range(4):
                data = level(model, off, slot, bones)
                if data:
                    levels[f"{file}/{n}/{slot}"] = data
    result.update(rigs=rigs, levels=levels, physics_groups=groups)
    return result


def recipe_signatures(db):
    """Compare field values, not table-relative offsets or coincidental row order."""
    presets = {db.val(p+fields[0xE6E17F14]):db.val(p+fields[0x9629979A],"Q")
               for p,fields in db.rows(0x78814510)}
    for pos, fields in db.rows(0x51019114):
        yield (presets[db.val(pos+fields[0x7204A391])],db.val(pos + fields[0xFB1F80FF]), db.val(pos + fields[0xE6E17F14]),
               db.val(pos + fields[0x5BDC13E3]), tuple(db.values(pos + fields[0xE89B8540])))


def crosscheck(lib, names):
    merged = vehicle.load(lib, "lights_and_vehicleinfo")
    keys = {merged.val(p + fields[0x9629979A], "Q") for p, fields in merged.rows(0x78814510)}
    combined = Counter(recipe_signatures(merged))
    separate = Counter()
    for name in sorted(names):
        separate.update(recipe_signatures(vehicle.load(lib, name + "/vehicleinfo")))
    return dict(model_keys_matched=sum(archive.name64(n) in keys for n in names),
                merged_recipes=sum(combined.values()), individual_recipes=sum(separate.values()),
                identical_signatures=sum((combined & separate).values()))


def census(lib):
    names = lib.vehicles()
    manifest = mounts(lib)
    content = lib.read(profiles.ARCHIVE, "vehiclecontent", "zmt")[0]
    priorities = Counter(priority_list(content))
    by_hash = {profiles.joaat(name): name for name in names}
    meta = {r.key for r in lib.entries(profiles.ARCHIVE) if r.kind == "zmt"}
    cars = list(assets(lib, manifest, names))
    return dict(
        names=len(names), priority_items=sum(priorities.values()), priority_distinct=len(priorities),
        priority_duplicates={by_hash.get(h, hex(h)): n for h, n in priorities.items() if n > 1},
        unmatched_priorities=[hex(h) for h in priorities.keys() - by_hash.keys()],
        unmatched_names=[by_hash[h] for h in by_hash.keys() - priorities.keys()],
        metadata={tag: sum(archive.name64(n + "/" + tag) in meta for n in names) for tag in META},
        merged=crosscheck(lib, names), mounts=manifest, car_count=len(cars)), cars


def summary(reports):
    bones = [v["rigs"][v["name"] + "_hi.zft"] for v in reports]
    keys = sorted(set.intersection(*[{b["name"] for b in rig} for rig in bones]))
    groups = [v["physics_groups"][v["name"] + "_hi.zft"] for v in reports]
    triangles = [v["levels"][v["name"] + "_hi.zft/0/0"]["triangles"] for v in reports]
    def consistent(v, columns):
        signatures = {tuple(tuple(b[k] for k in columns) for b in rig) for rig in v["rigs"].values()}
        return len(signatures) == 1 and len(v["rigs"]) == 3
    return dict(
        cars=len(reports), same_names_parents_tags=sum(consistent(v, ("name", "parent", "tag")) for v in reports),
        same_pivots=sum(consistent(v, ("name","pivot")) for v in reports),
        min_bones=min(map(len,bones)), max_bones=max(map(len,bones)), shared_bones=keys,
        high_triangles=[min(triangles), max(triangles)],
        physics_group_range=[min(map(len,groups)), max(map(len,groups))],
        same_groups=sum(len({tuple(g) for g in r["physics_groups"].values()}) == 1 for r in reports),
        unresolved_groups=sum(g.count("?") for g in groups),
        duplicate_tags=sum(len({b["tag"] for b in rig}) < len(rig) for rig in bones),
        level_counts=dict(Counter(len(v["levels"]) for v in reports)),
        refs_present={k: sum(bool(v["refs"][k]) for v in reports) for k in reports[0]["refs"]},
        with_unmapped_weights=[v["name"] for v in reports if any(
            c["unmapped_bones"] for l in v["levels"].values() for c in l["chunks"])]
    )


def donor_row(report):
    """Measure axle centres in the same model space as the rendered meshes."""
    stem = report["name"]
    hi = stem + "_hi.zft"
    bones = report["rigs"][hi]
    points = {b["name"]: b["pivot"] for b in bones}
    lf, rf, lr, rr = [points["wheel_" + k] for k in ("lf", "rf", "lr", "rr")]
    level = report["levels"][hi + "/0/0"]
    x, y, z = level["dimensions"]
    return {
        "model": stem,
        "category": report["path"].split("vehicles_cars_")[-1].removesuffix(".rpf"),
        "wheelbase": round(abs(lf[1]+rf[1]-lr[1]-rr[1])/2, 4),
        "front_track": round(abs(lf[0]-rf[0]), 4),
        "rear_track": round(abs(lr[0]-rr[0]), 4),
        "body_width": x, "body_length": y, "body_height": z,
        "door_bones": sum(f"door_{side}side_{end}" in points for side in "dp" for end in "fr"),
        "bones": len(bones), "physics_groups": len(report["physics_groups"][hi]),
        "body_triangles": level["triangles"], "levels": len(report["levels"]),
        "recipes": report["refs"]["recipes_32"],
    }


def write_table(reports, path, root):
    out = path.resolve()
    if out.is_relative_to(root) or out.suffix.lower() != ".csv":
        raise ValueError("Choose a new CSV file outside the game folder")
    rows = sorted(map(donor_row, reports), key=lambda r: (r["wheelbase"], r["model"]))
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), delimiter=";")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", default=os.environ.get("BTVI_TEST_GAME"))
    parser.add_argument("--models", nargs="+", default=["picador", "banshee", "baller2"])
    parser.add_argument("--all-cars", action="store_true")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--csv", type=Path, help="Short donor table sorted by wheelbase")
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])
    if not args.game:
        parser.error("Provide --game or BTVI_TEST_GAME")
    root = Path(args.game).resolve()
    lib = archive.library(root)
    overview, cars = census(lib)
    shared = vehicle.load(lib, "common_vehicle")
    part_ids = {shared.val(p+fields[0xE6E17F14]) for p,fields in shared.rows(0x0CAEF606)}
    requested = {name.lower() for name in args.models}
    reports = []
    for name, path in cars:
        if not args.all_cars and name not in requested:
            continue
        try:
            report = inspect(lib, name, path)
            report["recipes"] = recipe_links(lib, name, part_ids)
            reports.append(report)
        except Exception as exc:
            raise RuntimeError(f"Failed on {name} in {path}") from exc
    missing = requested - {v["name"] for v in reports}
    if not reports or (missing and not args.all_cars):
        raise ValueError(f"No matching car for {sorted(missing)}")
    totals = summary(reports)
    recipes = [r for v in reports for r in v["recipes"]]
    totals["selected_recipes"] = len(recipes)
    totals["recipes_with_unresolved_parts"] = sum(bool(r["unresolved"]) for r in recipes)
    print(json.dumps({k:v for k,v in overview.items() if k != "mounts"}))
    print(json.dumps({k:v for k,v in totals.items() if k != "shared_bones"}))
    print("Shared bone names", len(totals["shared_bones"]))
    if args.csv:
        write_table(reports, args.csv, root)
    if args.out:
        out = args.out.resolve()
        if out.is_relative_to(root) or out.suffix.lower() != ".json":
            raise ValueError("Choose a new JSON file outside the game folder")
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("x", encoding="utf-8") as file:
            json.dump(dict(overview=overview, summary=totals, models=reports), file, indent=2)
        print("Report written", out)


if __name__ == "__main__":
    main()

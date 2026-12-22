"""Read primary vehicle fragments and compare their rigs and weighted mesh owners across LODs."""

import argparse
from collections import Counter, defaultdict
import csv, gzip, json, sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from blender_tools_vi import archive, profiles
from blender_tools_vi.geometry import Resource
from blender_tools_vi.rig_layouts import WHEELS, DOOR, SEAT
from tools.fragment_physics import limits
from tools.vehicle_reference import mounts


def inspect_fragment(lib, n, loc):
    r = Resource(*lib.read(loc, n, "zft"))
    p = r.ptr
    u = r.u
    o = p(24)
    sk = p(o + 24)
    st = p(sk + 40)
    points = []
    rig = []
    errors = []
    for i, (k, parent, t, q, s) in enumerate(r.skeleton(o)):
        if not -1 <= parent < i:
            raise ValueError("Invalid parent")
        b = st + 80 * i
        mat = np.eye(4)
        mat[:3] = r.array(p(sk + 56) + 64 * i, "f", 16).reshape(4, 4)[:, :3].T
        if not np.all(np.isfinite(mat)):
            raise ValueError("invalid basis")
        if not np.allclose(t, mat[:3, 3], atol=1e-5):
            errors.append("translation")
        world = points[parent] @ mat if parent >= 0 else mat
        points.append(world)
        rig.append(
            dict(
                name=k,
                flags=u(b + 64, "H"),
                metadata=u(b + 66, "H"),
                parent=parent,
                tag=u(b + 74, "H"),
                joaat="%08x" % u(b + 28),
                pivot=world[:3, 3].round(6).tolist(),
                local_axes=mat[:3, :3].round(7).tolist(),
                local_xyz=t,
                quat=q,
                scale=s,
            )
        )
    if not rig:
        raise ValueError("no bones")
    names0 = {profiles.joaat(b["name"]): b["name"] for b in rig}
    joints = limits(r, o, names0)
    groups = []
    binds = []
    for gi in range(u(52, "H")):
        a = p(32) + gi * 112
        idx = u(a + 16, "H")
        if idx >= len(rig) or u(a + 8) != int(rig[idx]["joaat"], 16):
            errors.append("group")
        group = [idx, u(a + 22, "H"), u(a + 26, "H"), u(a + 28, "H")]
        groups.append(group)
    for bi in range(u(54, "H")):
        a = p(40) + bi * 80
        g = u(a + 72, "H")
        j = u(a + 74, "H")
        if j == 65535:
            continue
        if g >= len(groups) or not groups[g][2] <= bi < groups[g][3]:
            errors.append("child")
        bound = p(a + 48)
        binds.append([g, j, u(bound + 16, "B"), u(bound + 24)])
    levels = []
    for sl in range(4):
        if not u(o + 80 + sl * 8, "Q"):
            continue
        l = p(o + 80 + sl * 8)
        sections = []
        for model in r.pointers(l, u(l + 8, "H")):
            count = u(model + 54, "H")
            for j, geo in enumerate(r.pointers(model + 8, count)):
                vb = p(geo + 8)
                d = p(vb + 64)
                buf = p(vb + 24, True)
                nverts = u(d + 312, "Q") >> 10
                ids = set()
                for channel in [20, 21]:
                    w = u(d + 208 + channel, "B")
                    if not w:
                        continue
                    unit = w if w < 4 else w // 4
                    vals = (
                        r.array(buf + u(d + channel * 4), "<u%d" % unit, nverts * w // unit).reshape(
                            nverts, -1
                        )
                        & 4095
                    )
                    if u(d + 208 + channel - 4, "B") == vals.shape[1]:
                        weights = r.array(buf + u(d + (channel - 4) * 4), "B", vals.size).reshape(
                            vals.shape
                        )
                        vals = vals[weights > 0]
                    ids.update(map(int, np.unique(vals)))
                if any(v >= len(rig) for v in ids):
                    errors.append("vertex")
                sections.append(sorted(ids))
        levels.append(sections)
    return dict(
        rig=rig, joints=joints, groups=groups, collision=binds, levels=levels, errors=sorted(set(errors))
    )


def audit(base, path):
    path.mkdir(parents=True, exist_ok=False)
    lib = archive.library(base)
    names = sorted(lib.vehicles())
    if not names:
        raise ValueError("No vehicle catalogue")
    groups = defaultdict(
        lambda: dict(models=0, common=None, union=set(), wheel_patterns=set(), door_patterns=set())
    )
    files = defaultdict(list)
    for loc, _, ok in mounts(lib):
        if not ok or "/vehicles_" not in loc:
            continue
        for e in lib.entries(loc):
            if e.kind == "zft":
                files[e.key].append(loc)
    rows = []
    failure = []
    kinds = Counter()
    with gzip.open(path / "data.jsonl.gz", "xt", encoding="utf-8", compresslevel=2) as data:
        for n in names:
            cases = {}
            for suffix in ("_hi", "_mid", ""):
                stem = n + suffix
                key = archive.name64(stem)
                if len(files[key]) != 1:
                    failure.append([stem, "missing" if not files[key] else "ambiguous", files[key]])
                    continue
                loc = files[key][0]
                try:
                    result = inspect_fragment(lib, stem, loc)
                    cases[suffix] = result
                    data.write(
                        json.dumps(
                            dict(model=n, file=stem + ".zft", archive=loc, **result),
                            separators=(",", ":"),
                            allow_nan=False,
                        )
                        + "\n"
                    )
                except Exception as e:
                    failure.append([stem, str(e), loc])

            def same(fn):
                return len(cases) == 3 and all(fn(a) == fn(cases["_hi"]) for a in cases.values())

            rig = next(iter(cases.values()), {}).get("rig", [])
            group = (
                files[archive.name64(n)][0].split("/")[-1][9:-4]
                if files[archive.name64(n)]
                else "unknown"
            )
            kinds[group] += 1
            rows.append(
                dict(
                    model=n,
                    category=group,
                    zfts=len(cases),
                    levels=sum(len(a["levels"]) for a in cases.values()),
                    bones=len(rig),
                    hierarchy=same(
                        lambda a: [(b["name"], b["joaat"], b["tag"], b["parent"]) for b in a["rig"]]
                    ),
                    flags=same(lambda a: [(b["flags"], b["metadata"]) for b in a["rig"]]),
                    pivots=same(lambda a: [b["pivot"] for b in a["rig"]]),
                    axes=same(lambda a: [b["local_axes"] for b in a["rig"]]),
                    limits=same(lambda a: a["joints"]),
                    collision_links=same(lambda a: (a["groups"], [c[:3] for c in a["collision"]])),
                    errors=",".join(sorted({k for a in cases.values() for k in a["errors"]})),
                    wheel_nodes=sum(b["name"].startswith("wheel_") for b in rig),
                )
            )
            if len(cases) == 3:
                ref = cases["_hi"]
                mapping = {b["name"]: b for b in rig}

                def used(level):
                    return {rig[i]["name"] for section in level for i in section if i < len(rig)}

                owners = [used(level) for a in cases.values() for level in a["levels"]]
                door_names = sorted(k for k in mapping if DOOR.fullmatch(k))
                wheel_names = sorted(WHEELS.intersection(mapping))
                summary = groups[group]
                summary["models"] += 1
                summary["wheel_patterns"].add(tuple(wheel_names))
                summary["door_patterns"].add(tuple(door_names))
                summary["common"] = (
                    set(mapping) if summary["common"] is None else summary["common"] & mapping.keys()
                )
                summary["union"].update(mapping)
                rows[-1].update(
                    wheels=" ".join(wheel_names),
                    doors=" ".join(door_names),
                    seats=" ".join(sorted(k for k in mapping if SEAT.fullmatch(k))),
                    steering_x=mapping.get("steeringwheel", {}).get("pivot", [""])[0],
                    boot="boot" in mapping,
                    bonnet="bonnet" in mapping,
                    sliding=len(ref["joints"]["translation"]),
                    same_active=bool(owners) and all(x == owners[0] for x in owners),
                    active_bones=" ".join(str(len(x)) for x in owners),
                )
            if len(rows) % 80 == 0:
                print(len(rows), len(failure), flush=True)
    with (path / "inventory.csv").open("x", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
        w.writeheader()
        w.writerows(rows)
    info = dict(
        names=len(names),
        archives=len(kinds),
        fragments=sum(r["zfts"] for r in rows),
        levels=sum(r["levels"] for r in rows),
        same={
            k: sum(r[k] for r in rows)
            for k in ("hierarchy", "pivots", "axes", "flags", "limits", "collision_links")
        },
        warnings=[(r["model"], r["errors"]) for r in rows if r["errors"]],
        failures=failure,
        by_archive=kinds,
    )
    (path / "summary.json").write_text(json.dumps(info, indent=2))
    print(
        {k: v for k, v in info.items() if k not in ("by_archive", "warnings", "failures")},
        len(failure),
        failure[:2],
        info["warnings"][:4],
    )
    for group in groups.values():
        group["optional"] = sorted(group.pop("union") - group["common"])
        for k in ("common", "wheel_patterns", "door_patterns"):
            group[k] = sorted(group[k])
    (path / "families.json").write_text(json.dumps(groups, indent=2), encoding="utf-8")
    if failure or info["warnings"]:
        raise SystemExit("Incomplete inventory, check summary.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("new_folder", type=Path)
    args = parser.parse_args()
    audit(args.game, args.new_folder)

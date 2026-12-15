"""Trace declared RPF mounts and inspect external archive directories, read-only."""
import collections
import json
import os
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from blender_tools_vi import archive
from blender_tools_vi.stock_clone import Registry
from tools.vehicle_reference import mounts

ARCHIVES = 0x80AA47E6
FOLDERS = 0x6D94E06E


def string_at(db, pos):
    if db.data[pos + 15] & 128:
        raw = db.data[pos:pos + 15]
    else:
        size = db.u(pos + 8, "H")
        if not size:
            return ""
        start = db.resolve(db.u(pos, "Q"), size)
        raw = db.data[start:start + size]
    return raw.split(b"\0")[0].decode("ascii")


def pairs(db, kind, expected_stride):
    if db.strides.get(kind) != expected_stride:
        raise ValueError("Unexpected mount record stride")
    for tag, start, size in db.blocks.values():
        if tag == kind:
            if size % expected_stride:
                raise ValueError("Partial mount record")
            for pos in range(start, start + size, expected_stride):
                yield string_at(db, pos + 112), string_at(db, pos + 128)


def resolve_paths(folders, archives):
    roots = {}
    for alias, folder in folders:
        if folder.startswith("%ROOT%/"):
            if alias in roots:
                raise ValueError("Duplicate root device")
            roots[alias] = folder.removeprefix("%ROOT%/")
    for device, source in archives:
        prefix, sep, rest = source.partition(":/")
        if sep:
            source = roots[prefix + sep] + rest
        yield device, source


def changes(lib, loc):
    def xml(name):
        return ET.fromstring(lib.read(loc, archive.name64(name), "")[0])

    try:
        setup = xml("setup2.xml")
    except KeyError:
        return {}
    content = xml(setup.findtext("datFile"))
    groups = {item.text: group.findtext("NameHash")
              for group in setup.findall("contentChangeSetGroups/Item")
              for item in group.findall("ContentChangeSets/Item")}
    names = {}
    for node in content.findall("includedChangesets/Item/loadPath"):
        name = node.text.removeprefix("$(root)/")
        if loc == "common.rpf" and not name.endswith(("/ccs_core_vehicle.meta", "/ccs_core_vehicle_nonrpf.meta")):
            continue
        change = xml(name)
        for item in change.findall("fileList/Item/filename"):
            if item.text.endswith(".rpf"):
                path = item.text.removeprefix("$(target)/").removesuffix(".rpf")
                names[archive.name64(path)] = path
    return dict(setup=setup.findtext("deviceName"), names=names,
                vehicle_groups={k: v for k, v in groups.items() if k.startswith("core_vehicle")})


def scan(lib, loc, names):
    path, start, size = lib.locate(loc)
    counts = collections.Counter()
    known = {archive.name64(n + suffix): n + suffix for n in lib.vehicles()
             for suffix in ("", "_hi", "_mid", "_batchlod")}
    infos = {archive.name64(n + "/vehicleinfo") for n in lib.vehicles()}
    sources = collections.Counter()
    pending = [(start, size, loc)]
    while pending:
        base, length, source = pending.pop()
        counts["directories"] += 1
        for e in lib.index(path, base, length):
            if e.kind == "rpf":
                if e.cipher or e.chunks or e.size > e.stored or e.offset + e.size > length or not 0 < e.size < length:
                    raise ValueError(f"Unexpected nested archive in {loc}")
                pending.append((base + e.offset, e.size, names.get(e.key, f"{e.key:016x}")))
            elif e.kind in ("zft", "zbft"):
                counts[e.kind] += 1
                if e.kind == "zft" or known.get(e.key, "").startswith("picador"):
                    sources[source] += 1
                if e.key in known:
                    counts["stock_" + e.kind] += 1
                    if known[e.key].startswith("picador"):
                        counts[known[e.key] + "." + e.kind] += 1
            elif e.kind == "zmt":
                counts["zmt"] += 1
                if e.key in infos or e.key == archive.name64("vehiclecontent"):
                    counts["vehicle_metadata"] += 1
    return dict(counts=counts, fragment_sources=sources)


def audit(root):
    lib = archive.library(root)
    db = Registry(lib.read("appdata0.rpf", 0x336373B5566693F1, "")[0])
    rows = list(resolve_paths(pairs(db, FOLDERS, 168), pairs(db, ARCHIVES, 152)))
    disk = {p.relative_to(root).as_posix() for p in (root / "pack").rglob("*.rpf")}
    disk.update(p.name for p in root.glob("*.rpf"))
    declared = {path for _, path in rows}
    core = changes(lib, "common.rpf")
    dlc = ET.fromstring(lib.read("common.rpf", "data/dlclist.xml", "")[0])
    if dlc.tag != "SMandatoryPacksData" or dlc.find("Packs") is None:
        raise ValueError("Unexpected DLC list")
    vehicle_rows = mounts(lib)
    if {archive.name64(path.split(".rpf/", 1)[1][:-4]) for path, _, _ in vehicle_rows} != set(core["names"]):
        raise ValueError("Vehicle change set disagrees with mount audit")
    packs = {}
    for path in sorted(p for p in disk if p.startswith("pack/")):
        info = changes(lib, path)
        packs[path] = dict(setup=info.get("setup"), **scan(lib, path, info.get("names", {})))
    return dict(mandatory_packs=len(dlc.find("Packs")), declarations=rows,
                missing=sorted(declared - disk), unlisted=sorted(disk - declared),
                vehicle_groups=core["vehicle_groups"], vehicle_archives=len(vehicle_rows),
                unresolved=[p for p, _, found in vehicle_rows if not found], packs=packs)


if __name__ == "__main__":
    print(json.dumps(audit(Path(os.environ["BTVI_TEST_GAME"])), indent=2))

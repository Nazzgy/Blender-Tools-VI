"""Read-only registration checks and byte-preserving stock vehicle pack export.

The package follows the documented OpenSix vehicle manifest convention.
This module does not install packs, start processes or write game archives.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import struct
from zipfile import ZipFile, ZIP_STORED

from . import archive, profiles, vehicle

SUFFIXES = ("", "_hi", "_mid")
VEHICLE = 0x06B510A2
ARCHETYPE = 0x35113883
LOD_SET = 0xA73568B2


def validate_name(value, existing):
    if (not re.fullmatch(r"[a-z][a-z0-9_]{2,23}", value)
            or value.endswith(("_hi", "_mid", "_batchlod"))
            or re.fullmatch(r"con|aux|nul|prn|com[1-9]|lpt[1-9]", value)):
        raise ValueError("Choose a lowercase vehicle stem, 3 to 24 characters")
    if any(profiles.joaat(value) == profiles.joaat(n) or
           archive.name64(value) == archive.name64(n) for n in existing):
        raise ValueError("Name or key already belongs to a stock vehicle")
    return value


def checksum(data, check):
    # PSIN CHKS uses signed bytes and treats its size and checksum fields as zero.
    h = 0x3FAC7125
    for i, v in enumerate(memoryview(data).cast("b")):
        h = ((h + (0 if check+8 <= i < check+16 else v))*1025) & 0xFFFFFFFF
        h ^= h >> 6
    h = h*9 & 0xFFFFFFFF
    return ((h ^ (h >> 11))*32769) & 0xFFFFFFFF


class Registry:
    """Parse the class PSIN separately from resource-backed vehicle metadata."""
    def __init__(self, data):
        self.data = data
        chunks = {}
        at = 0
        while at < len(data):
            if at + 8 > len(data):
                raise ValueError("Truncated PSIN section")
            tag, length = struct.unpack_from(">4sI", data, at)
            if length < 8 or at+length > len(data):
                raise ValueError("Invalid PSIN section")
            chunks[tag] = at
            at += length
        if data[:4] != b"PSIN" or not {b"LRSC", b"CHKS", b"LSCH"} <= chunks.keys():
            raise ValueError("Missing PSIN sections")
        check = chunks[b"CHKS"]
        if check+16 > len(data) or struct.unpack_from(">II", data, check+8) != (len(data), checksum(data, check)):
            raise ValueError("PSIN checksum mismatch")
        start = chunks[b"LRSC"] + 8
        self.root = self.u(start+16)
        ntypes, _, nblocks = struct.unpack_from("<HHH", data, start+56)
        self.strides = {}
        for i in range(ntypes):
            pos = chunks[b"LSCH"] + 8 + 32*i
            self.strides[self.u(pos)] = self.u(pos+24)
        self.blocks = {}
        pos = (8 + 16*nblocks + 15) & ~15
        for i in range(nblocks):
            tag, size = struct.unpack_from("<II", data, 8 + i*16)
            if pos + size > int.from_bytes(data[4:8], "big"):
                raise ValueError("Block exceeds PSIN")
            self.blocks[i+1] = tag, pos, size
            pos = (pos + size + 15) & ~15

    def u(self, pos, fmt="I"):
        return struct.unpack_from("<"+fmt, self.data, pos)[0]

    def resolve(self, ptr, size=1):
        block = ptr & 0xfffff
        offset = (ptr >> 20) & ((1<<36)-1)
        if block not in self.blocks or offset + size > self.blocks[block][2]:
            raise ValueError("Invalid PSIN reference")
        return self.blocks[block][1] + offset

    def find(self, kind, key):
        stride = self.strides[kind]
        if stride < 16:
            raise ValueError("Invalid registry stride")
        matches = [pos for tag, start, size in self.blocks.values() if kind == tag
                   for pos in range(start, start+size-stride+1, stride)
                   if self.u(pos+8, "Q") == key]
        if len(matches) != 1:
            raise ValueError(f"Expected one {kind:08x} record, got {len(matches)}")
        return matches[0]

    def body(self, stem):
        key = archive.name64(stem)
        record = self.find(VEHICLE, key)
        arch = self.find(ARCHETYPE, key)
        root = self.blocks[self.root][1]
        total = self.u(root+40)
        start = self.resolve(self.u(root+48, "Q"), total*8)
        pointers = {self.resolve(self.u(start+i*8, "Q")) for i in range(total)}
        if not {record,arch} <= pointers:
            raise ValueError("Vehicle or archetype absent from registry root")
        ref = self.u(arch+24,"Q")
        lod = self.resolve(ref, self.strides[LOD_SET])
        if self.blocks[ref & 0xfffff][0] != LOD_SET:
            raise ValueError("Unexpected LOD set type")
        count = self.u(lod+8)
        base = self.resolve(self.u(lod+16,"Q"), 8*count)
        ids = [self.u(base+i*8,"Q") for i in range(count)]
        suffixes = {archive.name64(stem+s):s for s in SUFFIXES}
        if sorted(ids) != sorted(suffixes):
            raise ValueError("Unknown body references in class registry")
        return [suffixes[h] for h in ids], total

    def simulate(self, donor, name):
        """Grow only an in-memory PSIN copy and parse both registrations again."""
        return self.with_vehicle(donor, name)[1]

    def with_vehicle(self, donor, name):
        """Return a separate verified registry image and its offline comparison."""
        validate_name(name, {donor})
        for tag, start, size in self.blocks.values():
            if tag in (VEHICLE, ARCHETYPE) and any(
                self.u(at + 8, "Q") == archive.name64(name)
                for at in range(start, start + size, self.strides[tag])
            ):
                raise ValueError("Duplicate vehicle registry key")
        suffixes, count = self.body(donor)
        key = archive.name64(name)
        source = archive.name64(donor)
        additions = {i: bytearray() for i in self.blocks}

        def append(block, payload, flags=0):
            region = additions[block]
            offset = self.blocks[block][2] + len(region)
            if offset % 8:
                raise ValueError("Unaligned registry record")
            region.extend(payload)
            return block | (offset << 20) | (flags & (1 << 63))

        def copy_record(kind):
            at = self.find(kind,source)
            block = next(i for i, (t, start, size) in self.blocks.items()
                         if t == kind and start <= at < start+size)
            record = bytearray(self.data[at:at+self.strides[kind]])
            struct.pack_into("<Q",record,8,key)
            return block,record

        vehicle_block, vehicle_data = copy_record(VEHICLE)
        arch_block, arch = copy_record(ARCHETYPE)
        ptr = struct.unpack_from("<Q",arch,24)[0]
        start = self.resolve(ptr,self.strides[LOD_SET])
        lod = bytearray(self.data[start:start+self.strides[LOD_SET]])
        names = struct.unpack_from("<Q",lod,16)[0]
        new_ids = b"".join(struct.pack("<Q",archive.name64(name+s)) for s in suffixes)
        struct.pack_into("<Q",lod,16,append(names & 0xfffff,new_ids,names))
        struct.pack_into("<Q",arch,24,append(ptr & 0xfffff,lod,ptr))
        root = self.blocks[self.root][1]
        listing = self.u(root+48,"Q")
        block = listing & 0xfffff
        offset = self.resolve(listing,count*8)
        if offset+count*8 != sum(self.blocks[block][1:]) or additions[block]:
            raise ValueError("Unsupported registry root array layout")
        flag = self.u(offset,"Q")
        append(block,struct.pack("<QQ", append(vehicle_block,vehicle_data,flag),
                                 append(arch_block,arch,flag)))

        out = bytearray(self.data[:self.blocks[1][1]])
        for i, (_, pos, length) in self.blocks.items():
            body = bytearray(self.data[pos:pos+length])
            if i == self.root:
                struct.pack_into("<II",body,40,count+2,count+2)
            body.extend(additions[i])
            struct.pack_into("<I",out,12+(i-1)*16,len(body))
            out.extend(body)
            out.extend(bytes((-len(out))%16))
        original_end = int.from_bytes(self.data[4:8],"big")
        trailer = self.data[original_end:]
        struct.pack_into(">I",out,4,len(out))
        out.extend(trailer)
        if out[-20:-16] != b"CHKS":
            raise ValueError("Unexpected checksum location")
        struct.pack_into(">II",out,len(out)-12,len(out),checksum(out,len(out)-20))
        rebuilt = Registry(out)
        for stem in (donor,name):
            if rebuilt.body(stem) != (suffixes,count+2):
                raise ValueError(f"Unresolved class links for {stem}")
        for i, (_, pos, length) in self.blocks.items():
            at = rebuilt.blocks[i][1]
            original = bytearray(self.data[pos:pos+length])
            if i == self.root:
                struct.pack_into("<II",original,40,count+2,count+2)
            if out[at:at+length] != original:
                raise ValueError("Existing registry data changed")
        return bytes(out), {"old_root_records":count,"new_root_records":count+2,
                "donor_preserved":True, "candidate_resolved":True, "checksum_verified":True,
                "registered_in_game":False}

    def merged_files(self):
        pos = self.blocks[self.root][1] + 128
        n = self.u(pos)
        start = self.resolve(self.u(pos+8,"Q"), 16*n)
        result = []
        for i in range(n):
            off = start+16*i
            if self.data[off+15] & 128:
                raw = self.data[off:off+15]
            else:
                size = self.u(off+8,"H")
                where = self.resolve(self.u(off,"Q"), size)
                raw = self.data[where:where+size]
            result.append(raw.split(bytes(1))[0].decode("ascii"))
        return result


def write_pack(dest, category, donor, name, entries):
    """The installer derives target entry names from donor suffixes and manifest.name."""
    if set(entries) != {donor + suffix for suffix in SUFFIXES}:
        raise ValueError("Need the original three body fragments")
    manifest = {
        "version": 1, "name": name, "donor": donor, "class": category,
        "source": "Blender Tools VI stock identity experiment",
        "ownWheels": False, "displayName": None, "makeName": None,
        "entries": [{"entry": k, "file": k+".bin", "flags": flags, "kind": 3}
                    for k, (flags, _) in entries.items()],
        "notes": ["Stock body payloads preserved. Requires independent donor registration.",
                  "Do not redirect the donor. No modified Blender geometry is included."],
    }
    with dest.open("xb") as stream:
        try:
            with ZipFile(stream, "w", compression=ZIP_STORED) as pack:
                pack.writestr("manifest.json", json.dumps(manifest, indent=2))
                for entry, (_, payload) in entries.items():
                    pack.writestr(entry+".bin", payload)
            stream.flush()
            with ZipFile(dest) as pack:
                if json.loads(pack.read("manifest.json")) != manifest:
                    raise ValueError("Package manifest mismatch")
                for k, (_, payload) in entries.items():
                    if pack.read(k+".bin") != payload:
                        raise ValueError(f"{k} changed during packaging")
        except Exception:
            stream.close()
            dest.unlink(missing_ok=True)
            raise


def dependencies(lib, donor, name):
    info = vehicle.load(lib, donor + "/vehicleinfo")
    pos, fields = next(info.rows(0xE59AA857))
    requested = info.values(pos+fields[0x42A27F04])
    paths = {profiles.joaat(donor+"/"+f): f for f in
             ("vehicleinfostr", "handlinginfo", "lights", "hullinfo")}
    result = []
    for key in requested:
        if key not in paths:
            raise ValueError(f"Unknown metadata dependency {key:08x}")
        suffix = paths[key]
        old, new = donor+"/"+suffix, name+"/"+suffix
        data = lib.read(profiles.ARCHIVE,old,"zmt")[0]
        if data.count(struct.pack("<Q", archive.name64(donor))) != 1:
            raise ValueError(f"Cannot uniquely resolve model link in {old}")
        result.append(dict(source=old, planned=new, source_joaat=f"{key:08x}",
                           planned_joaat=f"{profiles.joaat(new):08x}"))
    return result


def prepare(root, donor, name, folder):
    """Stage an offline package. Never touch the live install or loader state."""
    root, folder = Path(root).resolve(), Path(folder).resolve()
    if folder.is_relative_to(root):
        raise ValueError("Use a staging folder outside the game")
    lib = archive.library(root)
    existing = lib.vehicles()
    if donor not in existing:
        raise ValueError("Select an existing car body")
    validate_name(name, existing)
    locations = []
    candidates = {archive.name64(name+s) for s in (*SUFFIXES, "_batchlod")}
    for cat in archive.CATEGORIES:
        loc = "levels.rpf/" + archive.CARS + cat + ".rpf"
        rows = lib.entries(loc)
        if candidates.intersection(r.key for r in rows):
            raise ValueError(f"Entry name collision in {loc}")
        if any(r.key == archive.name64(donor) and r.kind == "zft" for r in rows):
            locations.append(("cars_"+cat, loc))
    if len(locations) != 1:
        raise ValueError("Expected one car archive for the donor")
    category, location = locations[0]
    content = Registry(lib.read(profiles.ARCHIVE, "vehiclecontent", "zmt")[0])
    merged = content.merged_files()
    if "lights_and_vehicleinfo" not in merged or "common_vehicle" not in merged:
        raise ValueError("Unexpected merged metadata layout")
    registry = Registry(lib.read(location, "vehicles_"+category, "zmt")[0])
    order, total = registry.body(donor)
    for tag, start, size in registry.blocks.values():
        if tag in (VEHICLE, ARCHETYPE):
            if any(registry.u(pos+8, "Q") in candidates
                   for pos in range(start, start+size, registry.strides[tag])):
                raise ValueError("A target key already exists in the registry")
    deps = dependencies(lib, donor, name)
    reserved = {archive.name64(name+"/"+suffix) for suffix in
                ("vehicleinfo","vehicleinfostr","handlinginfo","hullinfo","lights")}
    if reserved.intersection(e.key for e in lib.entries(profiles.ARCHIVE)):
        raise ValueError("Metadata key collision")
    if candidates.intersection(e.key for e in lib.entries("levels.rpf/"+archive.BATCH+".rpf")):
        raise ValueError("Batch name collision")
    merged_data = vehicle.load(lib, "lights_and_vehicleinfo")
    registered = {merged_data.val(pos+fields[0x9629979A],"Q")
                  for pos,fields in merged_data.rows(0x78814510)}
    if archive.name64(donor) not in registered or archive.name64(name) in registered:
        raise ValueError("Unexpected merged model record")
    simulation = registry.simulate(donor, name)
    entries, checks = {}, []
    for suffix in SUFFIXES:
        stem = donor + suffix
        record = lib.match(lib.entries(location),stem,"zft")
        data, virtual = lib.read(location,stem,"zft")
        flags = record.resource_flags
        if not flags or not virtual or (flags & 0x7ffffff0) != virtual or (
                (flags >> 32) & 0xfffffff0) + virtual != len(data):
            raise ValueError(f"{stem} page layout mismatch")
        entries[stem] = (flags, data)
        checks.append(dict(source=stem, target=name+suffix, bytes=len(data),
                           source_key=f"{record.key:016x}", target_key=f"{archive.name64(name+suffix):016x}",
                           sha256=hashlib.sha256(data).hexdigest()))
    report = dict(status="offline-only", donor=donor, target=name, category=category,
                  model_key=f"{archive.name64(name):016x}", joaat=f"{profiles.joaat(name):08x}",
                  donor_key=f"{archive.name64(donor):016x}", class_root_count=total, registry_trial=simulation,
                  planned_lod_order=[name+s for s in order], merged_sources=merged,
                  metadata_plan=deps, bodies=checks, installed=False, spawned=False,
                  limitations=["No archive edits or runtime registration", "No separate Batch model",
                               "Donor redirection must be disabled by the installer"])
    folder.mkdir(parents=True,exist_ok=True)
    pack = folder/(name+".o6veh")
    record = folder/(name+".btvi-clone.json")
    if record.exists() or pack.exists():
        raise FileExistsError("Choose a new staging folder or target name")
    write_pack(pack, category, donor, name, entries)
    report["package_sha256"] = hashlib.sha256(pack.read_bytes()).hexdigest()
    with record.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2)
    return report

"""In-memory PSIN mount experiment. No archive writer or installation step."""
import json
import os
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from blender_tools_vi import archive, profiles
from blender_tools_vi.stock_clone import Registry, checksum
from tools.pack_audit import ARCHIVES, FOLDERS, pairs, resolve_paths, string_at


def index(db):
    root = db.blocks[db.root][1]
    buckets, count, ptr = struct.unpack_from("<IIQ", db.data, root + 16)
    if buckets != 4 or ptr != 3:
        raise ValueError("Unexpected device map")
    start = db.resolve(ptr, buckets * 272)
    result = {}
    for bucket in range(buckets):
        base = start + bucket * 272
        for slot, ctrl in enumerate(db.data[base:base + 16]):
            if ctrl == 128:
                continue
            key, ref = struct.unpack_from("<I4xQ", db.data, base + 16 + 16 * slot)
            if key in result or key & 127 != ctrl or (key >> 7) & 3 != bucket:
                raise ValueError("Unrecognized device map slot")
            kind = db.blocks[ref & 0xfffff][0]
            pos = db.resolve(ref, db.strides[kind])
            result[key] = (kind, ref, string_at(db, pos + 128) if kind in (ARCHIVES, FOLDERS) else None)
    if len(result) != count:
        raise ValueError("Device count mismatch")
    return result


def group(db):
    if db.blocks[5][0] != 0x720F3999 or db.blocks[5][2] != 224:
        raise ValueError("Unexpected group table")
    count, capacity, ptr = struct.unpack_from("<IIQ", db.data, db.blocks[5][1] + 144)
    if count != capacity or ptr & 0xfffff != 9:
        raise ValueError("Unexpected group list")
    return struct.unpack_from(f"<{count}I", db.data, db.resolve(ptr, count * 4))


def rebuild(db, blocks):
    out = bytearray(db.data[:db.blocks[1][1]])
    for i, block in blocks.items():
        struct.pack_into("<I", out, 12 + 16 * (i - 1), len(block))
        out.extend(block)
        out.extend(bytes(-len(out) % 16))
    struct.pack_into(">I", out, 4, len(out))
    out.extend(db.data[int.from_bytes(db.data[4:8], "big"):])
    if out[-20:-16] != b"CHKS":
        raise ValueError("Unsupported trailer")
    struct.pack_into(">II", out, len(out) - 12, len(out), checksum(out, len(out) - 20))
    return Registry(bytes(out))


def trial(lib):
    db = Registry(lib.read("appdata0.rpf", 0x336373B5566693F1, "")[0])
    before, original = index(db), group(db)
    if [db.blocks[i][0] for i in (4, 7, 8, 9)] != [16, ARCHIVES, FOLDERS, 74]:
        raise ValueError("Unrecognized block order")
    blocks = {i: bytearray(db.data[p:p+n]) for i, (_, p, n) in db.blocks.items()}
    if rebuild(db, blocks).data != db.data:
        raise ValueError("Lossy source round trip")

    def encode(text):
        raw = text.encode("ascii")
        if len(raw) < 16:
            return raw.ljust(15, b"\0") + bytes([128 + len(raw)])
        ref = 4 | len(blocks[4]) << 20
        blocks[4].extend(raw + b"\0")
        return struct.pack("<QHHI", ref, len(raw), len(raw) + 1, 1)

    extra = []
    for label, block, template, alias, path in (
        ("btvi_device", 8, "%ROOT%/pack/story000/", "btvi_GC:/", "%ROOT%/pack/btvi/"),
        ("btvi_pack", 7, "story000_GC:/story000.rpf", "btvi:/", "btvi_GC:/btvi.rpf"),
    ):
        key = profiles.joaat(label)
        refs = [before[k][1] for k in original if k in before and before[k][2] == template]
        if len(refs) != 1 or refs[0] & 0xfffff != block or key in before:
            raise ValueError("Ambiguous mount template or key")
        stride = db.strides[db.blocks[block][0]]
        start = db.resolve(refs[0], stride)
        row = bytearray(db.data[start:start+stride])
        row[112:144] = encode(alias) + encode(path)
        base = ((key >> 7) & 3) * 272
        slot = blocks[3].index(128, base, base + 16) - base
        blocks[3][base + slot] = key & 127
        struct.pack_into("<I4xQ", blocks[3], base + 16 + slot * 16, key, block | len(blocks[block]) << 20)
        blocks[block].extend(row)
        extra.append(key)
    struct.pack_into("<I", blocks[db.root], 20, len(before) + len(extra))
    combined = original + tuple(extra)
    struct.pack_into("<IIQ", blocks[5], 144, len(combined), len(combined), 9 | len(blocks[9]) << 20)
    blocks[9].extend(struct.pack(f"<{len(combined)}I", *combined))
    check = rebuild(db, blocks)
    after = index(check)
    if not before.items() <= after.items() or group(check) != combined:
        raise ValueError("Device map or group changed unexpectedly")
    paths = list(resolve_paths(pairs(check, FOLDERS, 168), pairs(check, ARCHIVES, 152)))
    if paths[-1] != ("btvi:/", "pack/btvi/btvi.rpf") or [after[k][2] for k in extra] != [
            "%ROOT%/pack/btvi/", "btvi_GC:/btvi.rpf"]:
        raise ValueError("New mount failed to resolve")
    return dict(device_entries=[len(before), len(after)], group_entries=[len(original), len(combined)],
                candidate=paths[-1], installed=False, runtime_tested=False)


if __name__ == "__main__":
    print(json.dumps(trial(archive.library(Path(os.environ["BTVI_TEST_GAME"]))), indent=2))

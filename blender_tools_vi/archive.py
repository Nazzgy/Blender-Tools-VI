"""Read local RPF9 containers without launching the game or writing archive data."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import re
import struct
import zlib

MASK = (1 << 64) - 1
TYPES = "rpf zmf zdr zft zdd ztd zbn zbd zpd zbs zsd zmt zsc zcs zdatb zbdr zbdd zbft zvert".split()


def rol(x, n):
    x &= MASK
    return ((x << n) | (x >> (64 - n))) & MASK


def final(x):
    for mult in (0xFF51AFD7ED558CCD, 0xC4CEB9FE1A85EC53):
        x = ((x ^ (x >> 33)) * mult) & MASK
    return x ^ (x >> 33)


def name64(name):
    """Lower lane of MurmurHash3 x64 128, seed zero."""
    raw = name.lower().encode("utf8")
    a = b = 0
    u, v = 0x87C37B91114253D5, 0x4CF5AD432745937F
    for i in range(0, len(raw), 16):
        block = raw[i:i+16]
        x, y = struct.unpack("<QQ", block.ljust(16, b"\0"))
        a ^= rol(x * u, 31) * v & MASK
        if len(block) == 16:
            a = ((rol(a, 27) + b) * 5 + 0x52DCE729) & MASK
        b ^= rol(y * v, 33) * u & MASK
        if len(block) == 16:
            b = ((rol(b, 31) + a) * 5 + 0x38495AB5) & MASK
    a ^= len(raw)
    b ^= len(raw)
    a = (a + b) & MASK
    return (final(a) + final((a + b) & MASK)) & MASK


def number(data, pos, fmt="I"):
    return struct.unpack_from("<" + fmt, data, pos)[0]


def check(value, problem="Invalid RPF9 layout"):
    if not value:
        raise ValueError(problem)


class Reader:
    """Version-specific transforms read from local game resources, never saved."""
    def __init__(self, path):
        with path.open("rb") as f:
            def read(address, count):
                f.seek(address - 0x140001200)
                data = f.read(count)
                check(len(data) == count, "Unsupported resource layout")
                return data

            self.transforms = {}
            self.iv = {i: read(addr, 16) for i, addr in
                       [(4, 0x1462FD470), (1, 0x1462FD460)]}
            tables = {}
            for ident, addr, size in struct.iter_unpack("<QQQ", read(0x1466E5900, 24 * 24)):
                if size != 4340:
                    continue
                block = read(addr, size)
                reverse = number(block, 0) == 0x4E3B9B8E
                if reverse not in tables:
                    origin = 0x146036F30 if reverse else 0x146040F30
                    buf = read(origin, 20480)
                    check(len(set(buf[:256])) == 256, "Unsupported game build")
                    tables[reverse] = (buf[:4096], struct.unpack_from("<4096I", buf, 4096))
                self.transforms[ident >> 32, reverse] = (
                    *tables[reverse], struct.unpack_from("<60I", block, 4), block[244:])

    def blocks(self, data, ident, reverse=True):
        check((ident, reverse) in self.transforms, "Unsupported archive encoding")
        sub, lut, words, last = self.transforms[ident, reverse]
        order = [(i + (-4 if reverse else 4) * (i % 4)) % 16 for i in range(16)]
        keys = struct.pack(">60I", *words)
        if len(data) >= 1024:
            try:
                import numpy as np  # bundled with Blender
            except ImportError:
                pass
            else:
                rows = np.frombuffer(data, np.uint8).reshape(-1, 16)
                offsets = np.arange(16) * 256
                table = np.asarray(lut, dtype=np.uint32)
                state = np.frombuffer(sub, np.uint8)[offsets + rows] ^ np.frombuffer(keys[:16], np.uint8)
                for k in range(4, 56, 4):
                    transformed = table[state + offsets][:, order].reshape(-1, 4, 4)
                    words4 = np.bitwise_xor.reduce(transformed, axis=2) ^ np.asarray(words[k:k+4], np.uint32)
                    state = np.ascontiguousarray(words4, dtype=">u4").view(np.uint8).reshape(-1,16)
                return np.frombuffer(last, np.uint8)[offsets + state[:, order]].tobytes()
        result = bytearray()
        for start in range(0, len(data), 16):
            state = bytes(sub[i * 256 + x] ^ keys[i] for i, x in enumerate(data[start:start+16]))
            for k in range(4, 56, 4):
                t = [lut[256 * j + state[j]] for j in order]
                state = struct.pack(">4I", *(words[k + j] ^ t[q] ^ t[q+1] ^ t[q+2] ^ t[q+3]
                                             for j, q in enumerate((0, 4, 8, 12))))
            result.extend(last[i*256 + state[j]] for i, j in enumerate(order))
        return result

    def decode(self, data, ident, iv):
        check(len(data) % 16 == 0)
        plain = self.blocks(data, ident)
        return bytes(a ^ b for a, b in zip(plain, iv + data))

    def toc(self, data):
        group = data[46] >> 1
        count = number(data, 26, "H")
        base = 64 + ((count + 1) // 2) * 16
        columns = base + number(data, 28)
        start = columns - number(data, 48)
        check(64 <= start <= columns <= len(data) and count <= 128)
        if group:
            check(group in self.iv, "Unsupported RPF9 variant")
            data[64:start] = self.decode(data[64:start], 0x10000001 if group == 4 else 1, self.iv[group])
        for i in range(count):
            kind, offset = struct.unpack_from("<II", data, 64 + 8*i)
            if kind == 1:
                pos = base + offset
                ident = number(data, pos)
                data[start:] = self.decode(data[start:], ident, data[pos+6:pos+22])
                break
        return (columns + 15) & ~15


@lru_cache(maxsize=2)
def reader(root):
    path = next(root.glob("game_*_master.exe"), None)
    if path is None:
        raise ValueError("Select the original game installation folder")
    return Reader(path)


@dataclass(frozen=True)
class Record:
    key: int
    kind: str
    offset: int
    stored: int
    size: int
    virtual: int
    chunks: tuple
    cipher: bytes
    deflated: bool
    resource_flags: int | None = None


def chunks(data, at):
    relative, count, stride, mode = struct.unpack_from("<IHBB", data, at)
    check(stride == 8 and mode in (2, 3, 4))
    for j in range(count):
        x = number(data, at + relative + 8*j, "Q")
        if mode == 2:
            yield ((x >> 28) & 0xFFFFFF0) - (x >> 58 & 15), (x & 0xFFFFFF) << 4, x >> 62
        elif mode == 3:
            yield 65536 - (x >> 16 & 65535), 65536 - (x & 65535), x >> 60 & 3
        else:
            yield ((x >> 24) & 0xFFFFFF0) - (x >> 52 & 15), x & 0xFFFFFFF, x >> 56 & 3


def records(data, desc, length):
    cols, trailer, count = struct.unpack_from("<HHI", data, 32)
    width = data[44]
    check(width in (1, 2, 4) and 0 < cols <= 128 and trailer < cols)
    row = width * (cols - trailer)
    idx = desc + 24*cols
    start = (idx + count*row + 7) & ~7
    check(start <= len(data))
    fields = []
    for c in range(cols-trailer):
        field, n, rel, stride = struct.unpack_from("<QIIH", data, desc + 24*c)
        fields.append((field, n, start + rel, stride))
    for i in range(count):
        pos = {}
        for j, (field, n, base, stride) in enumerate(fields):
            k = number(data, idx+i*row+j*width, {1:"B", 2:"H", 4:"I"}[width])
            if k < n:
                pos[field] = base + stride*k
        digest = number(data, pos[0x73BCB72DCE74F11F], "Q")
        virtual = 0
        resource_flags = None
        if 0xBA180AFB232D1B4B in pos:
            a,b,stored,off,kind,flag = struct.unpack_from("<4IBB", data, pos[0xBA180AFB232D1B4B])
            # Keep both page words intact. The size calculation below discards flags.
            resource_flags = a | (b << 32)
            virtual = a & 0x7FFFFFF0
            size = virtual + (b & ~15)
        elif 0x33F70DFAF2C50989 in pos:
            off,stored,size = struct.unpack_from("<QQQ", data, pos[0x33F70DFAF2C50989])
            kind,flag = off >> 40 & 255, off >> 48 & 255
            off &= (1 << 40)-1
            stored &= (1 << 40)-1
            size &= (1 << 44)-1
        else:
            stored,off,size = struct.unpack_from("<IIQ", data, pos[0x4EAA16DD829995BC])
            kind,flag = size >> 48 & 255, size >> 56
            size &= (1 << 48)-1
        check((off + stored)*16 <= length)
        chunk = pos.get(0xE0C12D7A5D4884C5)
        enc = pos.get(0x286030A358A789FB)
        ext = TYPES[kind] if kind < len(TYPES) else "" if kind == 255 else f"type{kind}"
        yield Record(digest, ext, off*16, stored*16, size, virtual,
                     tuple(chunks(data,chunk)) if chunk else (), bytes(data[enc:enc+64]) if enc else b"",
                     bool(flag), resource_flags)


def directory(root, path, offset=0, length=None):
    if length is None:
        length = path.stat().st_size
    with path.open("rb") as f:
        f.seek(offset)
        h = f.read(64)
        check(len(h) == 64 and h[:4] == b"9FPR", "Not an RPF9 archive")
        end = number(h, 8)
        check(64 <= end <= min(length, 64 << 20))
        data = bytearray(h + f.read(end-64))
    desc = reader(root).toc(data)
    return list(records(data, desc, length))

def payload(root, path, base, rec):
    check(max(rec.size, rec.stored) <= 512 << 20, "Entry too large for in-memory import")
    with path.open("rb") as f:
        f.seek(base + rec.offset)
        raw = f.read(rec.stored)
    check(len(raw) == rec.stored)
    data = bytearray(raw[16:] if rec.virtual else raw)
    if rec.cipher:
        meta = rec.cipher
        ident = number(meta, 0)
        head, block, skip, tail = struct.unpack_from("<4Q",meta,24)
        iv = int.from_bytes(meta[6:22],"big")
        limit = max(len(data)-tail, head)
        spans = [(0,min(head,len(data)))]
        if block:
            spans.extend((i,min(limit,i+block)) for i in range(head,limit,block+skip))
        spans.append((limit,len(data)))
        for start,end in spans:
            if end <= start:
                continue
            counters = b"".join(((iv+i) % (1<<128)).to_bytes(16,"big")
                                for i in range(start//16, (end+15)//16))
            mask = reader(root).blocks(counters,ident,False)[start%16:]
            data[start:end] = bytes(a^b for a,b in zip(data[start:end],mask))
    if not rec.chunks:
        if not rec.deflated:
            return bytes(data[:rec.size])
        result = zlib.decompressobj(-15).decompress(data,rec.size+1)
        check(len(result)==rec.size)
        return result
    output = bytearray()
    position = 0
    for size, expected, codec in rec.chunks:
        check(0 <= size <= len(data)-position and len(output)+expected <= rec.size)
        piece = data[position:position+size]
        position += (size+15)&~15
        if codec == 3:
            inflater = zlib.decompressobj()
            piece = inflater.decompress(piece,expected+1)
            check(inflater.eof,"Truncated compressed block")
        check(len(piece)==expected,"Invalid chunk size")
        output.extend(piece)
    check(len(output)==rec.size)
    return bytes(output)


CARS = "levels/americas/vehicles/vehicles_cars_"
CATEGORIES = "classic compact convertible coupe custom electric hyper luxury muscle off-road pickup sedan sport sport-classic super suv".split()
WHEELS = "levels/americas/vehicles/vehicles_wheels"
BATCH = "levels/americas/props/batchslod/am_veh_batchlod"
METADATA = "packs/base/data/vehicles/vehicle_metadata"
COMMON = [WHEELS, BATCH, METADATA, "_common/assetlods", "common_vehicle",
          "vehiclecontent", "lights_and_vehicleinfo", "textures/vehicle_common",
          "ttdb/globalduplicates.ztdup"] + [CARS + c for c in CATEGORIES]
COMMON.extend("levels/americas/vehicles/vehicles_" + n for n in
              "motorbikes trucks boats_small boats_large buses mods_common police vans quads trailers flyers".split())


def normalize(name):
    value = name.replace("\\", "/")
    check(":" not in value and not any(x in (".","..","") for x in value.split("/")), "Unsafe path")
    return value


def metadata_names(data, keys):
    """Recognise names in a string pool, including a possible one-byte prefix."""
    names = set()
    for match in re.finditer(rb"([A-Za-z0-9_]{2,49})\0", data):
        word = match[1].decode("ascii").lower()
        for stem in (word, word[1:]):
            if len(stem) >= 2 and name64(stem + "/vehicleinfo") in keys:
                names.add(stem)
                break
    return names


class Library:
    def __init__(self, root):
        self.root = root.resolve()
        self.names = {name64(name):name for name in COMMON}
        self.vocabulary = {}
        self.browsed = set()
        self.directories = {}

    def add_car(self, name):
        for suffix in ("", "_hi", "_mid", "_batchlod", "/vehicleinfo", "/vehicleinfostr",
                       "/lights", "/handlinginfo", "/hullinfo"):
            self.names[name64(name + suffix)] = name + suffix

    def label(self, rec):
        name = self.names.get(rec.key) or self.vocabulary.get(rec.key) or f"{rec.key:016x}"
        return name + ("." + rec.kind if rec.kind else "")

    def locate(self, archive):
        parts = normalize(archive).split(".rpf/")
        path = (self.root / (parts.pop(0).removesuffix(".rpf") + ".rpf")).resolve()
        check(path.is_relative_to(self.root) and path.is_file(), "Missing game archive")
        start, size = 0, path.stat().st_size
        for part in parts:
            records_here = self.index(path, start, size)
            r = self.match(records_here, part.removesuffix(".rpf"), "rpf")
            check(r.size <= r.stored and not r.cipher and not r.chunks)
            start, size = start + r.offset, r.size
        return path, start, size

    def index(self, path, start, size):
        key = path,start,size
        if key not in self.directories:
            if len(self.directories) >= 48:
                self.directories.pop(next(iter(self.directories)))
            self.directories[key] = directory(self.root, path, start, size)
        return self.directories[key]

    def entries(self, location):
        return self.index(*self.locate(location))

    def match(self, entries, stem, kind):
        if isinstance(stem,int):
            code = stem
        else:
            code = int(stem,16) if re.fullmatch("[0-9a-fA-F]{16}",stem) else name64(stem)
        for rec in entries:
            if rec.key == code and rec.kind == kind:
                return rec
        raise KeyError(f"Missing entry {stem}.{kind}")

    def read(self, location, stem, kind):
        path, start, size = self.locate(location)
        rec = self.match(self.index(path,start,size),stem,kind)
        return payload(self.root,path,start,rec),rec.virtual

    def vehicles(self):
        if hasattr(self, "vehicle_names"):
            return self.vehicle_names
        names = set()
        loc = "packs.rpf/" + METADATA + ".rpf"
        path, base, size = self.locate(loc)
        entries = self.index(path, base, size)
        # A content list is a source of candidates, never proof of a loadable model.
        index = next((e for e in entries if e.kind == "zmt" and e.key == name64("vehiclecontent")), None)
        known = set()
        if index and index.size <= 2 << 20:
            data = payload(self.root, path, base, index)
            names.update(metadata_names(data, {e.key for e in entries if e.kind == "zmt" and e.virtual}))
            for name in names:
                self.add_car(name)
                known.add(name64(name + "/vehicleinfo"))
        for rec in sorted(entries, key=lambda r:r.offset):
            if rec.key in known:
                continue
            if rec.kind != "zmt" or not rec.virtual or rec.size > (2 << 20):
                continue
            content = payload(self.root,path,base,rec)
            if b"\x57\xa8\x9a\xe5" not in content:
                continue
            for stem in metadata_names(content, {rec.key}):
                self.add_car(stem)
                names.add(stem)
        self.vehicle_names = names
        return names


@lru_cache(maxsize=1)
def library(root):
    return Library(root)

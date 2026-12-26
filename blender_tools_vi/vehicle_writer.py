"""Write loose RSC8 vehicle fragments from a scene or a compatible template."""

import re
import struct
import numpy as np

from . import archive, meshlets, profiles, textures
from .geometry import Resource

V, P = 0x50000000, 0x60000000
BLOCK = 65536
BODIES = (("_hi.zft", ("High",)), ("_mid.zft", ("Mid", "Low")), (".zft", ("Base",)))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check_id(stem):
    require(re.fullmatch("[a-z][a-z0-9_]{0,47}", stem), "Use a lowercase vehicle ID")
    require(not re.fullmatch("con|prn|aux|nul|com[1-9]|lpt[1-9]", stem), "Reserved vehicle ID")


def check_target(source, dest, stem):
    check_id(stem)
    require(dest.parent.is_dir(), "Create the parent folder before exporting")
    require(not dest.exists(), "Choose a new export folder")
    if source is not None:
        require(
            not dest.resolve().is_relative_to(source.resolve()),
            "Choose a new export folder outside the source directory",
        )


def resource_bytes(virtual, physical, version):
    require(
        version >> 8 == 0x1F
        and 0 < len(virtual) < 1 << 28
        and len(physical) < 1 << 28
        and not (len(virtual) | len(physical)) & 15,
        "Unsupported RSC8 section sizes",
    )
    return (
        struct.pack(
            "<4sIII", b"RSC8", version, len(virtual) | (version >> 4 & 15), len(physical) | (version & 15)
        )
        + virtual
        + physical
    )


def read_resource(blob):
    require(len(blob) >= 16, "Missing RSC8 header")
    magic, version, system, graphics = struct.unpack_from("<4sIII", blob)
    end = system & ~15
    require(
        magic == b"RSC8"
        and version == 0x1F00 + ((system & 15) << 4) + (graphics & 15)
        and 0 < end < 1 << 28
        and len(blob) == 16 + end + (graphics & ~15),
        "Expected an unpacked, two-section RSC8 resource",
    )
    return Resource(blob[16:], end)


def check_span(length, start, size):
    """Offsets are linear on disk. A native pointer cannot span two RSC8 blocks."""
    split = length - length % BLOCK
    require(0 <= start <= start + size <= length, "Resource allocation outside section")
    require(not start < split < start + size, "Allocation crosses the resource block boundary")


def seal_section(section):
    # Keep every allocation in the contiguous head. A separate empty 16-byte
    # tail preserves the two-block layout of the supported vehicle templates.
    # Even all-zero bytes at the end may belong to a live array.
    require(len(section) > 0, "Empty vehicle section")
    section.extend(bytes((-len(section)) % BLOCK + 16))


def finish_vehicle(virtual, physical, version):
    info = Resource(virtual, len(virtual)).ptr(8)
    require(virtual[info + 8 : info + 10] == b"\x02\x02", "Expected two blocks per vehicle section")
    for section in (virtual, physical):
        used = len(section)
        seal_section(section)
        check_span(len(section), 0, used)
    return resource_bytes(virtual, physical, version)


def verify_blocks(r, lod_count):
    """Replay the contiguous table reads made after the loader fixes up each pointer."""
    o = r.ptr(24)
    info = r.ptr(8)
    require(r.data[info + 8 : info + 10] == b"\x02\x02", "Wrong vehicle block counts")
    table_at = r.ptr(o + 176)
    for pos, stride in ((0, 4), (16, 4), (32, 4), (48, 4), (64, 80)):
        check_span(r.end, r.ptr(table_at + pos), r.u(table_at + pos + 8, "H") * stride)
    for slot in range(lod_count):
        ls = r.ptr(o + 80 + slot * 8)
        for model in r.pointers(ls, r.u(ls + 8, "H")):
            n = r.u(model + 54, "H")
            for off, stride in ((8, 8), (24, 32), (32, 2), (40, 144)):
                count = n + int(off == 24 and n > 1)
                check_span(r.end, r.ptr(model + off), count * stride)
    for size in (r.end, len(r.data) - r.end):
        require(size > BLOCK and size % BLOCK == 16, "Unsealed RSC8 block layout")
    require(not any(r.data[r.end - 16 : r.end]) and not any(r.data[-16:]), "Nonempty vehicle tail")


def alloc(dst, value, alignment=16):
    dst.extend(bytes(-len(dst) % alignment))
    at = len(dst)
    dst.extend(bytes(value))
    return at


def link(buf, field, target, base=V):
    struct.pack_into("<Q", buf, field, base + target)


def table(buf, field, content, count):
    require(0 < count <= 65535, "Invalid resource table size")
    link(buf, field, alloc(buf, content))
    struct.pack_into("<HH", buf, field + 8, count, count)


def pointers(items):
    return struct.pack("<" + "Q" * len(items), *(V + x for x in items))


def shader_addresses(r):
    group = r.ptr(r.ptr(24) + 16)
    return r.pointers(group + 16, r.u(group + 24, "H"))


def params(r, s):
    t = r.ptr(s + 32)
    n, total = r.u(t + 1, "B"), r.u(t + 4, "B")
    require(n <= total and t + 8 + total * 8 <= r.end, "Invalid shader parameter table")
    return [struct.unpack_from("<II", r.data, t + 8 + i * 8) for i in range(total)], n


def reference(r, s, index):
    slot = r.ptr(s + 16) + 8 * index
    if not r.u(slot, "Q"):
        return None
    tex = r.ptr(slot)
    if not r.u(tex + 48, "Q"):
        return None
    return tex, r.ptr(tex + 48)


def shader_sources(high):
    out = {}
    for s in shader_addresses(high):
        out.setdefault((high.u(s), high.u(s + 57, "B")), s)
    return out


def shader_record(dst, src, s, bucket, images, overrides):
    """Clone a complete instance. Keep the shader's own parameter order and opaque bytes."""
    params_list, n = params(src, s)
    old = src.ptr(s + 8)
    size = src.u(s + 58, "H")
    tex = src.ptr(s + 16) - old
    require(
        src.ptr(old) == old + 8
        and tex + 8 * n + 32 == size
        and old + size <= src.end
        and src.u(s + 24, "Q") < 256
        and not src.u(s + 40, "Q")
        and not src.u(s + 48, "Q"),
        "Unsupported shader record layout",
    )
    new = alloc(dst, src.data[s : s + 64])
    data = alloc(dst, src.data[old : old + size])
    link(dst, new + 8, data)
    link(dst, data, data + 8)
    link(dst, new + 16, data + tex)
    # Copy the definition with the same offsets as its original instance.
    t = src.ptr(s + 32)
    link(dst, new + 32, alloc(dst, src.data[t : t + 8 + 8 * len(params_list)]))
    dst[new + 57] = bucket
    dst[new + 60] = 1 << bucket
    missing = set(images)
    for i, (h, d) in enumerate(params_list[:n]):
        require(d == i * 4, "Unexpected texture descriptor")
        ref = reference(src, s, i)
        if ref is None:
            require(
                h not in images and src.u(src.ptr(s + 16) + 8 * i, "Q") == 0,
                f"Texture input {h:08x} has no reference template",
            )
            continue
        a, b = ref
        require(
            src.u(b - 16, "Q") == 6 and src.u(b, "Q") == V + b - 11 and not src.u(a + 24, "Q"),
            "Unsupported external texture handle",
        )
        record = alloc(dst, src.data[a : a + 80])
        key = alloc(dst, src.data[b - 16 : b + 16])
        link(dst, record + 48, key + 16)
        link(dst, key + 16, key + 5)
        link(dst, data + tex + 8 * i, record)
        if h in images:
            k = images[h]
            struct.pack_into("<I", dst, key + 8, profiles.joaat(k))
            struct.pack_into("<Q", dst, key + 24, archive.name64(k))
            missing.remove(h)
    require(not missing, f"Unbound texture inputs: {missing}")
    constants = dict(params_list[n:])
    for h, values in overrides.items():
        d = constants.get(h, 0)
        off = (d >> 8) & 16383
        require(
            d & 255 == 3 and d >> 22 == len(values) and 8 + off + 4 * len(values) <= tex,
            f"Unexpected constant layout for {h:08x}",
        )
        struct.pack_into("<" + "f" * len(values), dst, data + 8 + off, *values)
    return new


def dictionary(v, phy, group, images):
    """Create a sorted embedded dictionary. One key per distinct encoded map."""
    if not images:
        struct.pack_into("<Q", v, group + 8, 0)
        return
    ordered = sorted(images, key=profiles.joaat)
    codes = [profiles.joaat(k) for k in ordered]
    require(
        len(set(codes)) == len(codes) and len({archive.name64(k) for k in ordered}) == len(codes),
        "Texture key collision",
    )
    refs = []
    for k in ordered:
        w, h, fmt, mips, payload = images[k]
        unit = textures.BC[fmt]
        offset = alloc(phy, payload, 65536)
        obj = alloc(v, 112)
        key = alloc(v, 32)
        struct.pack_into("<QQQQ", v, key, 6, profiles.joaat(k), V + key + 5, archive.name64(k))
        struct.pack_into("<IHHI", v, obj + 8, len(payload) // unit, unit, 8, 0x980)
        link(v, obj + 24, offset, P)
        link(v, obj + 40, obj + 80)
        link(v, obj + 48, key + 16)
        struct.pack_into("<HHHBBBBB", v, obj + 56, w, h, 1, 1, fmt, 5, 0, mips)
        struct.pack_into("<H", v, obj + 70, 1)
        struct.pack_into("<I", v, obj + 76, 2)
        struct.pack_into("<HHI", v, obj + 96, 0x241, 65535, 0xFFFFFFFF)
        refs.append(obj)
    d = alloc(v, 64)
    link(v, group + 8, d)
    struct.pack_into("<I", v, d + 24, 1)
    table(v, d + 32, struct.pack("<" + "I" * len(codes), *codes), len(codes))
    table(v, d + 48, pointers(refs), len(refs))


def verify_dictionary(r, images):
    group = r.ptr(r.ptr(24) + 16)
    if not images:
        require(not r.u(group + 8, "Q"), "Unexpected dictionary")
        return
    d = r.ptr(group + 8)
    refs = r.pointers(d + 48, r.u(d + 56, "H"))
    require(len(refs) == r.u(d + 40, "H") == len(images), "Incomplete texture dictionary")
    for j, k in enumerate(sorted(images, key=profiles.joaat)):
        obj = refs[j]
        w, h, fmt, mips, raw = images[k]
        at = r.ptr(obj + 24, True)
        require(
            (at - r.end) % 4096 == 0
            and r.u(r.ptr(d + 32) + 4 * j) == profiles.joaat(k)
            and r.u(r.ptr(obj + 48) + 8, "Q") == archive.name64(k)
            and struct.unpack_from("<HHHBBBBB", r.data, obj + 56) == (w, h, 1, 1, fmt, 5, 0, mips)
            and r.u(obj + 8) * r.u(obj + 12, "H") == len(raw)
            and r.data[at : at + len(raw)] == raw,
            f"Texture readback failed for {k}",
        )


def units(v):
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-14)


def frame(attr, faces):
    pos = attr[:, :3][faces]
    uv = attr[:, 6:8][faces]
    normals = attr[:, 3:6].copy()
    normals[np.linalg.norm(normals, axis=1) < 0.01] = [0, 0, 1]
    normal = units(normals)
    p = normal / np.abs(normal).sum(1, keepdims=True)
    octa = np.where(
        p[:, 2:3] < 0, (1 - np.abs(p[:, 1::-1])) * np.where(p[:, :2] < 0, -1.0, 1.0), p[:, :2]
    )
    bits = np.rint((octa + 1) * 511.5).astype("I")
    u, v = (uv[:, 1] - uv[:, 0]).T
    s, t = (uv[:, 2] - uv[:, 0]).T
    sign = np.sign(u * t - s * v)[:, None]
    e1 = pos[:, 1] - pos[:, 0]
    e2 = pos[:, 2] - pos[:, 0]
    tang = units((e1 * t[:, None] - e2 * v[:, None]) * sign)
    bitang = units((e2 * u[:, None] - e1 * s[:, None]) * sign)
    tv = np.zeros_like(normal)
    bv = np.zeros_like(normal)
    for col in faces.T:
        np.add.at(tv, col, tang)
        np.add.at(bv, col, bitang)
    x, y, z = normal.T
    h = np.where(z < 0, -1.0, 1.0)
    a = -1 / (h + z)
    b = x * y * a
    b1 = np.column_stack([1 + h * x * x * a, h * b, -h * x])
    b2 = np.column_stack([b, h + y * y * a, -y])
    angle = np.arctan2(-(tv * b2).sum(1), (tv * b1).sum(1))
    phi = np.rint(angle * 1024 / (2 * np.pi)).astype("i").astype("I") & 1023
    flip = ((np.cross(normal, tv) * bv).sum(1) > 0).astype("I")
    return 0x80000000 | bits[:, 0] | (bits[:, 1] << 10) | (phi << 20) | (flip << 30)


# Mapping from the GPU stream header to the vertex declaration's semantic IDs.
SLOTS = [0, 24, 4, 28, 29, 8, 16, 17, 20, 21, 12, 9, 25, 26, 30, 31, 32, 33, 10, 11, None, None, None]


def rigid_deformation(points, bone):
    """Direct slot 17 records, independent of the quantized position stream.

    The first u16 selects a rigid joint instead of a deformation cell. The
    three remaining lanes are UNORM16 in the vehicle's [-4, 4] metre frame.
    """
    require(0 <= bone < 1024, "Invalid rigid deformation owner")
    points = np.asarray(points, dtype=np.float64)
    require(
        np.isfinite(points).all() and np.max(np.abs(points)) <= 4.0,
        "Rigid deformation position outside +/-4 m. Check units and origin offset.",
    )
    records = np.empty((len(points), 4), dtype="<u2")
    records[:, 0] = 0x8000 | int(bone)
    records[:, 1:] = np.rint((points + 4.0) * (65535.0 / 8.0))
    return records


def check_deformation(records, points, bone):
    require(
        records.shape == (len(points), 4) and np.all(records[:, 0] == (0x8000 | int(bone))),
        f"Deformation owner mismatch for bone {bone}",
    )
    decoded = records[:, 1:].astype(np.float64) * (8.0 / 65535.0) - 4.0
    require(
        np.max(np.abs(decoded - points)) <= 4.0 / 65535.0 + 1e-7,
        f"Deformation position mismatch for bone {bone}",
    )


def deformation_records(r, g):
    vb = r.ptr(g + 8)
    decl = r.ptr(vb + 64)
    data = r.ptr(vb + 24, True)
    count = r.u(decl + 312, "Q") >> 10
    offset = r.u(decl + 4 * 33)
    header = r.u(data + 4 * 17)
    require(
        r.data[decl + 208 + 33] == 8
        and r.data[decl + 260 + 33] == 16
        and header & 255 == 0x42
        and (header >> 8) * 2 == offset
        and 0 < count <= 65535
        and 128 <= offset
        and offset + count * 8 <= r.u(vb + 8) * 4,
        "Invalid deformation stream descriptor",
    )
    return r.array(data + offset, "<u2", count * 4).reshape(count, 4)


def vertex(src, vb, desc, attr, faces, bone):
    n = len(attr)
    data = bytearray(src.array(src.ptr(vb + 24, True), "B", 128).tobytes())
    low, step, words, decoded = meshlets.quantized(attr[:, :3], faces)
    struct.pack_into("<3fI3ff", data, 96, *low, 2, *step, 4.0)
    uv = attr[:, 6:8]
    packed = np.rint(uv * 8192)
    wide = packed.min() < -32768 or packed.max() > 32767
    if wide:
        # Keep a tiled primary UV unwrapped. Same declaration as stock float2 streams.
        desc[208 + 28], desc[260 + 28], data[12] = 8, 16, 66
    stride = 0
    for k in range(52):
        if not desc[260 + k]:
            struct.pack_into("<I", desc, 4 * k, 128)
            continue
        w = desc[208 + k]
        stride += w
        if k == 0:
            a = words
        elif k == 33:
            a = rigid_deformation(decoded, bone)
        elif k == 4:
            a = frame(attr, faces)
        elif k == 9:
            x, y, z = np.rint((attr[:, 3:6] + 1) * 511.5).clip(0, 1023).astype("<u4").T
            a = x | (y << 10) | (z << 20) | 0xC0000000
        elif k == 20:
            a = np.full(n, bone, dtype="<u2")
        elif k in (24, 25, 26):
            start = 8 + 4 * (k - 24)
            a = attr[:, start : start + 4].astype("B")
        elif 28 <= k <= 31:
            a = (
                uv.astype("<f4")
                if w == 8
                else (packed if not wide else np.rint((uv - np.floor(uv)) * 8192)).astype("<i2")
            )
        else:
            raise ValueError(f"Unexpected channel {k}")
        require(a.nbytes == n * w, f"Unexpected stride for channel {k}")
        off = alloc(data, a.tobytes(), 4)
        struct.pack_into("<I", desc, 4 * k, off)
        tag = SLOTS.index(k) * 4
        require(struct.unpack_from("<I", data, tag)[0] != 0, "Missing vertex stream descriptor")
        struct.pack_into("<I", data, tag, ((off // 2) << 8) | data[tag])
    require(stride <= 255 and n <= 65535, "Vertex stream overflow")
    flags = struct.unpack_from("<Q", desc, 312)[0] & 3
    struct.pack_into("<Q", desc, 312, (n << 10) | (stride << 2) | flags)
    data.extend(bytes(-len(data) % 4))
    return data, decoded


def source_geo(r, models):
    for m in models:
        for g in r.pointers(m + 8, r.u(m + 54, "H")):
            d = r.ptr(r.ptr(g + 8) + 64)
            if [r.data[d + 208 + k] for k in (0, 4, 9, 16, 20, 24, 25, 26, 28, 29, 30, 31, 33)] == [
                8,
                4,
                4,
                0,
                2,
                4,
                4,
                4,
                4,
                4,
                4,
                4,
                8,
            ]:
                return g
    raise ValueError("The template has no supported rigid vehicle declaration")


def add_geometry(src, g, v, phy, attr, f, spans, bone):
    p = src.ptr
    vb, rec = p(g + 8), p(g + 64)
    ib, d = p(rec), p(vb + 64)
    desc = bytearray(src.data[d : d + 320])
    data, xyz = vertex(src, vb, desc, attr, f, bone)
    indices = meshlets.encode(xyz, spans, bone)
    struct.pack_into("<I", indices, 0, 0xC0020000 | len(spans))
    ng = alloc(v, src.data[g : g + 80])
    record = alloc(v, src.data[rec : rec + 32])
    link(v, ng + 64, record)
    refs = sum(len(a) for a, b in spans)
    struct.pack_into("<HHI", v, record + 8, len(spans), len(f), 0x80000080 | (refs << 8))
    for obj, buf, field, length in ((vb, data, ng + 8, 80), (ib, indices, record, 64)):
        new = alloc(v, src.data[obj : obj + length])
        link(v, field, new)
        struct.pack_into("<I", v, new + 8, len(buf) // 4)
        link(v, new + 24, alloc(phy, buf), P)
        view = p(obj + 40)
        link(v, new + 40, alloc(v, src.data[view : view + 32]))
        if obj == vb:
            link(v, new + 64, alloc(v, desc))
    box = np.stack((xyz.min(0) - 0.001, xyz.max(0) + 0.001))
    return ng, box


def geometry_records(src, models, groups, v, phy):
    g = source_geo(src, models)
    records = []
    extra = max(0, len(models) - len(groups))
    for (shader, bone), arrays in groups.items():
        attr = np.concatenate(arrays).reshape(-1, 20)
        require(len(attr) > 0 and np.isfinite(attr).all(), "Invalid vertex data")
        # Keep coincident positions with different loop normals, UVs or colours distinct.
        _, first, inv = np.unique(attr.view("V160").ravel(), return_index=True, return_inverse=True)
        faces = inv.reshape(-1, 3)
        repeated = np.flatnonzero(
            (faces[:, 0] == faces[:, 1]) | (faces[:, 0] == faces[:, 2]) | (faces[:, 1] == faces[:, 2])
        )
        if len(repeated):
            faces[repeated] = len(first) + np.arange(3 * len(repeated)).reshape(-1, 3)
            first = np.r_[first, (3 * repeated[:, None] + np.arange(3)).ravel()]
        start = 0
        # A small, single-material replacement can still have multiple model lists.
        # Split along triangle boundaries without inventing dummy faces.
        splits = min(extra, len(faces) - 1)
        extra -= splits
        for batch in np.array_split(faces, splits + 1):
            for ids, f, spans in meshlets.partition(batch):
                ng, box = add_geometry(src, g, v, phy, attr[first[ids]], f, spans, bone)
                records.append((ng, box, shader, bone, start, len(f)))
                start += len(f)
        require(start == len(faces), "Incomplete mesh partition")
    return records


def bbox(box):
    return struct.pack("<8f", *box[0], 0, *box[1], 0)


def union(boxes):
    return np.stack((np.min([b[0] for b in boxes], 0), np.max([b[1] for b in boxes], 0)))


def rigid_masks(size, bones):
    """Model +40 points to a fixed 0x90-byte record per geometry, including root."""
    require(0 < size <= 1024, "Unsupported skeleton size for vehicle masks")
    masks = bytearray()
    for bone in bones:
        require(0 <= bone < size, f"Rigid bone {bone} outside skeleton of {size}")
        masks.extend((1 | (1 << int(bone))).to_bytes(0x90, "little"))
    return masks


def verify_masks(r, model, size, bones):
    """Check all records independently, including padding and bits above the last bone."""
    n = r.u(model + 54, "H")
    at = r.ptr(model + 40)
    require(
        r.u(model + 20) == size and len(bones) == n and at + n * 144 <= r.end,
        "Incomplete geometry bone mask table",
    )
    for i, bone in enumerate(bones):
        begin = at + i * 144
        mask = int.from_bytes(r.data[begin : begin + 144], "little")
        require(
            mask.bit_length() <= size and 0 <= bone < size and mask == (1 | (1 << int(bone))),
            f"Invalid bone mask on model {model}, geometry {i}, expected root and {bone}",
        )


def draw_lists(src, v, phy, levels, chassis=None):
    o = src.ptr(24)
    table_at = src.ptr(o + 176)
    all_rows, ranges = [], []
    checks = []
    for slot, groups in enumerate(levels):
        lst = src.ptr(o + 80 + slot * 8)
        models = src.pointers(lst, src.u(lst + 8, "H"))
        rows = geometry_records(src, models, groups, v, phy)
        require(len(rows) >= len(models), "Not enough primitive groups for this model template")
        for i, m in enumerate(models):
            part = rows[len(rows) * i // len(models) : len(rows) * (i + 1) // len(models)]
            n = len(part)
            require(n <= 255 and src.u(m + 20) == len(src.skeleton(o)), "Unsupported model size")
            table(v, m + 8, pointers([a[0] for a in part]), n)
            struct.pack_into("<H", v, m + 54, n)
            boxes = [row[1] for row in part]
            if n > 1:
                boxes.insert(0, union(boxes))
            link(v, m + 24, alloc(v, b"".join(map(bbox, boxes))))
            link(v, m + 32, alloc(v, struct.pack("<" + "H" * n, *(row[2] for row in part))))
            size = src.u(m + 20)
            if chassis:
                size = len(chassis.joints)
                require(src.u(m + 48, "H") & 2047 == src.u(m + 20), "Unexpected model bone count")
                struct.pack_into("<I", v, m + 20, size)
                struct.pack_into("<H", v, m + 48, (src.u(m + 48, "H") & ~2047) | size)
            mask = rigid_masks(size, [row[3] for row in part])
            for geom, _, shader, bone, start, count in part:
                if chassis:
                    struct.pack_into("<I", v, geom + 44, size)
                checks.append((slot, shader, bone, start, count))
            link(v, m + 40, alloc(v, mask))
            ranges.append((len(all_rows), len(all_rows) + n))
            all_rows.extend(part)
    n = len(all_rows)
    require(n < 65536, "Too many geometry records")
    # Repeat source UV-density estimates when an editable mesh splits.
    old = src.ptr(table_at)
    require(src.u(table_at + 8, "H") == 4 * src.u(table_at + 56, "H"), "Unexpected UV table")
    density = src.data[old : old + src.u(table_at + 8, "H") * 4]
    table(v, table_at, (density * (n * 16 // len(density) + 1))[: 16 * n], 4 * n)
    table(v, table_at + 32, b"".join(struct.pack("<HH", *pair) for pair in ranges), len(ranges))
    table(v, table_at + 48, b"".join(struct.pack("<HH", i, i + 1) for i in range(n)), n)
    basis = struct.pack("<12f", 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0)
    table(v, table_at + 64, b"".join(bbox(row[1]) + basis for row in all_rows), n)
    box = union([row[1] for row in all_rows])
    centre = box.mean(0)
    struct.pack_into("<4f", v, o + 32, *centre, np.linalg.norm(box[1] - centre))
    v[o + 48 : o + 80] = bbox(box)
    # Include the unchanged physical bounds in the fragment sphere.
    c = src.ptr(src.ptr(16) + 32)
    bounds = np.stack([src.array(c + a, "f", 3) for a in (48, 32)])
    outer = union([box, chassis.box if chassis else bounds])
    centre = outer.mean(0)
    struct.pack_into("<4f", v, 128, *centre, np.linalg.norm(outer[1] - centre))
    return checks


def verify(r, specs, images, levels, checks, grid=None, stats=None):
    if grid is not None:
        grid.render_map.verify(r, bool(r.u(160, "Q")))
    verify_blocks(r, len(levels))
    o = r.ptr(24)
    size = len(r.skeleton(o))
    cursor = 0
    geometries = []
    for slot in range(len(levels)):
        ls = r.ptr(o + 80 + 8 * slot)
        for model in r.pointers(ls, r.u(ls + 8, "H")):
            end = cursor + r.u(model + 54, "H")
            verify_masks(r, model, size, [row[2] for row in checks[cursor:end]])
            geometries.extend(r.pointers(model + 8, end - cursor))
            cursor = end
    require(cursor == len(checks), "Geometry and mask counts differ")
    verify_dictionary(r, images)
    ss = shader_addresses(r)
    require(len(ss) == len(specs), "Shader count mismatch")
    for s, (effect, bucket, maps, overrides) in zip(ss, specs):
        require((r.u(s), r.u(s + 57, "B")) == (effect, bucket), "Wrong material assignment")
        fields, n = params(r, s)
        for k, key in maps.items():
            i = next(i for i, (h, d) in enumerate(fields[:n]) if h == k)
            ref = reference(r, s, i)
            require(
                ref
                and r.u(ref[1] + 8, "Q") == archive.name64(key)
                and r.u(ref[1] - 8) == profiles.joaat(key)
                and key in images,
                f"Wrong image binding for {key}",
            )
        for key, values in overrides.items():
            d = dict(fields[n:])[key]
            off = r.ptr(r.ptr(s + 8)) + ((d >> 8) & 16383)
            require(
                np.array_equal(r.array(off, "f", len(values)), np.float32(values)),
                "Shader constant mismatch",
            )
    refs = {
        (i, k): np.concatenate(arrays) for i, groups in enumerate(levels) for k, arrays in groups.items()
    }
    parts = ((i, sh, mesh) for i in range(len(levels)) for sh, mesh in r.parts(o, i))
    for g, (i, sh, (v, f, c)), (slot, shader, bone, start, count) in zip(
        geometries, parts, checks, strict=True
    ):
        require(
            i == slot and sh == shader and len(f) == count and np.all(c[20][:, 0] == bone),
            "LOD, index or rigid bone mismatch",
        )
        records = deformation_records(r, g)
        bound = grid is not None and grid.deforms(bone)
        if bound:
            error = grid.check(records, v, bone)
        else:
            check_deformation(records, v, bone)
        if stats is not None:
            key = "cell_vertices" if bound else "rigid_vertices"
            stats[key] = stats.get(key, 0) + len(v)
            if bound:
                stats["max_error_m"] = max(stats.get("max_error_m", 0), error)
        src = refs[i, (sh, bone)][start : start + count]
        actual = v[f].astype(float)
        require(np.max(np.abs(actual - src[:, :, :3])) <= 0.0002, "Position mismatch")
        before = meshlets.cross(src[:, :, :3])
        after = meshlets.cross(actual)
        require(
            np.all(((after * before).sum(1) > 0) | np.all(before == 0, axis=1)),
            "Inverted triangles after encoding",
        )
        uv = c[28][f].astype(float)
        uv[:, :, 1] = 1 - uv[:, :, 1]
        require(np.allclose(uv, src[:, :, 6:8], atol=0.000063, rtol=1e-7), "UV mismatch")
        for j in range(3):
            require(
                np.array_equal(c[24 + j][f], src[:, :, 8 + j * 4 : 12 + j * 4]), "Colour channel mismatch"
            )
    return sum(c[-1] for c in checks)


def identity(r, label):
    """The fragment and its physics archetype share a name. The drawable has a suffix."""
    plain = r.ptr(168)
    tagged = r.ptr(r.ptr(24) + 168)
    require(plain == r.ptr(r.ptr(16) + 24), "Unexpected archetype name pointer")
    for pos, end in ((plain, b"\0"), (tagged, b".#ft\0")):
        expected = label.encode("ascii") + end
        require(
            r.data[pos : pos + len(expected)] == expected, f"Unexpected template name. Expected {label}"
        )
    return plain, tagged


def rename(v, r, old, new):
    # Never overwrite adjacent packed strings when the destination ID is longer.
    plain, tagged = identity(r, old)
    if old == new:
        return
    for pos, end, links in (
        (plain, b"\0", (168, r.ptr(16) + 24)),
        (tagged, b".#ft\0", (r.ptr(24) + 168,)),
    ):
        require(
            v.count(struct.pack("<Q", V + pos)) == len(links), "Unexpected extra fragment name reference"
        )
        dest = alloc(v, new.encode("ascii") + end)
        for field in links:
            link(v, field, dest)
        v[pos : pos + len(old) + len(end)] = bytes(len(old) + len(end))


def build_fresh(stem, suffix, specs, images, levels, chassis, grid=None, *, damage_shaders=()):
    """Experimental authored vehicle. No reference vehicle, game files or fallback."""
    from . import vehicle_fragment, vehicle_mesh, vehicle_surfaces

    check_id(stem)
    require(suffix in dict(BODIES) and len(levels) == len(dict(BODIES)[suffix]), "Wrong vehicle LODs")
    require(chassis is not None, "A template-free export requires a scene rig and collision")
    require(specs and all(levels), "Each LOD needs geometry and materials")
    for level in levels:
        for shader, bone in level:
            require(0 <= shader < len(specs), "Unknown material index")
            require(0 <= bone < len(chassis.joints), "Unknown joint index")
    v = vehicle_fragment.create(stem, suffix, chassis)
    if grid is not None and suffix == ".zft":
        grid.write(v, chassis)
    elif grid is not None:
        grid.render_map.write(v, False)
    if grid is not None:
        grid.render_map.verify(Resource(v, len(v)), suffix == ".zft")
    phy = bytearray()
    vehicle_surfaces.write(v, phy, specs, images, damage_shaders=damage_shaders)
    checks = vehicle_mesh.draw_lists(v, phy, levels, chassis, grid)
    vehicle_fragment.draw_masks(v, levels)
    if chassis.window_maps:
        from . import vehicle_windows

        vehicle_windows.write(v, chassis, specs, levels, checks)
    vehicle_mesh.verify_lod_ranges(Resource(v, len(v)), len(levels))
    return finish_vehicle(v, phy, 0x1F62), checks


def build(template, high, specs, images, levels, names=None, chassis=None):
    r = read_resource(template)
    o = r.ptr(24)
    require(list(r.drawables()) == [o], "Only single-drawable vehicle templates are supported")
    v = bytearray(r.data[: r.end])
    if names:
        rename(v, r, *names)
    if chassis:
        chassis.write(v)
    phy = bytearray()
    group = r.ptr(o + 16)
    records = []
    for effect, bucket, maps, overrides in specs:
        # Match the complete shader record, including non-editable parameter descriptors.
        source = r
        available = shader_sources(r)
        origin = (effect, bucket)
        if origin not in available:
            source = high
            available = shader_sources(high)
        if origin not in available and effect == 0x412DA645 and bucket == 0:
            origin = (effect, 3)
        require(origin in available, f"Missing source shader {effect:08x}, bucket {bucket}")
        records.append(shader_record(v, source, available[origin], bucket, maps, overrides))
    table(v, group + 16, pointers(records), len(records))
    checks = draw_lists(r, v, phy, levels, chassis)
    dictionary(v, phy, group, images)
    version = struct.unpack_from("<I", template, 4)[0]
    return finish_vehicle(v, phy, version), checks

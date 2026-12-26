"""Author native rest poses and composite box/disc physics in vehicle fragments.

The ZFT shell provides the drawable and archetype. New bone records, name
indices, rigid children, transforms, moments and BVH come from the scene.
"""

from collections import defaultdict
from dataclasses import dataclass
import math
import re
import struct
import numpy as np

from . import vehicle_box_mesh
from .geometry import Resource
from .profiles import joaat
from .vehicle_writer import alloc, link, pointers, require, union


@dataclass
class Joint:
    name: str
    parent: int
    world: np.ndarray
    limits: tuple | None = None
    flags: int = 0xC077
    metadata: int = 3


def rotations(r, drawable):
    """Local XYZ minimum and maximum angles, keyed by native name ID."""
    if not r.u(drawable + 144, "Q"):
        return {}
    header = r.ptr(drawable + 144)
    count = r.u(header + 40, "I")
    if not count:
        return {}
    records = r.ptr(header + 48)
    require(count <= 4096 and records + count * 48 <= r.end, "Invalid rotation limits")
    result = {}
    for i in range(count):
        *angles, key = struct.unpack_from("<3f4x3f4xI", r.data, records + i * 48)
        require(key not in result, "Duplicate rotation limits")
        result[key] = tuple(angles)
    return result


# Primitive bounds store a contact at +76. Geometry bounds use face slots.
SURFACE_IDS = {
    "DEFAULT": 0,
    "BODY": 0x3056,
    "SIDE_GLASS": 0x364F,
    "WINDSCREEN": 0x5DCC,
    "TYRE": 0x317B,
}


@dataclass
class Collider:
    name: str
    bone: str
    kind: int
    world: np.ndarray
    half: tuple
    mass: float
    surface: str = "AUTO"
    triangle_box: bool = False

    @property
    def bound_kind(self):
        return 4 if self.triangle_box else self.kind

    @property
    def bound_half(self):
        return np.asarray(self.half) + vehicle_box_mesh.PAD if self.triangle_box else self.half

    @property
    def surface_id(self):
        from .rig_layouts import WHEELS

        if self.surface == "AUTO":
            # Retain the previous contact values when reopening older scenes.
            return SURFACE_IDS["TYRE"] if self.kind == 8 and self.bone in WHEELS else 0
        require(self.surface in SURFACE_IDS, f"{self.name}: unknown collision surface")
        return SURFACE_IDS[self.surface]


def tag(name):
    value = 0
    for ch in name.upper().encode("ascii"):
        value = (value << 4) + ch
        high = value & 0xF0000000
        value = (value ^ (high >> 24)) & ~high
    return value % 0xFE8F + 0x170


def name_tree(names):
    """Radix tree with relative sibling, first child and signed value offsets."""
    require(len(names) == len(set(names)) and all(names), "Duplicate or empty bone name")
    tree = {}
    for i, name in enumerate(names):
        node = tree
        for c in name:
            node = node.setdefault(c, {})
        node[None] = i
    dst = bytearray(4)
    refs = []

    def visit(node):
        previous = None
        pending = []
        for ch in sorted(k for k in node if k is not None):
            child = node[ch]
            word = ch
            while None not in child and len(child) == 1:
                sub, child = next(iter(child.items()))
                word += sub
            at = len(dst)
            if previous is not None:
                struct.pack_into("<H", dst, previous, at - previous)
            previous = at
            dst.extend(bytes(6) + word.encode("ascii") + b"\0")
            refs.append((at, child.get(None)))
            if len(child) > int(None in child):
                pending.append((at, child))
        for at, child in pending:
            struct.pack_into("<H", dst, at + 2, len(dst) - at)
            visit(child)

    visit(tree)
    end = len(dst)
    require(end + 2 * len(names) < 32768, "Bone names exceed the short-offset table")
    struct.pack_into("<HH", dst, 0, len(names), end)
    for at, i in refs:
        d = len(dst) - at
        struct.pack_into("<h", dst, at + 4, d if i is not None else -d)
        if i is not None:
            dst.extend(struct.pack("<H", i))
    return dst


def read_names(data):
    n, end = struct.unpack_from("<HH", data)
    result = {}
    seen = set()

    def visit(pos, prefix):
        while True:
            require(4 <= pos < end and pos not in seen, "Invalid bone name branch")
            seen.add(pos)
            skip, sub, ref = struct.unpack_from("<HHh", data, pos)
            label = prefix + bytes(data[pos + 6 : data.index(0, pos + 6, end)]).decode("ascii")
            if ref > 0:
                require(end <= pos + ref < end + 2 * n, "Invalid name index")
                result[label] = struct.unpack_from("<H", data, pos + ref)[0]
            if sub:
                visit(pos + sub, label)
            if not skip:
                break
            pos += skip

    visit(4, "")
    require(len(result) == n, "Incomplete bone name table")
    return result


def rigid(m):
    require(
        m.shape == (4, 4)
        and np.isfinite(m).all()
        and np.allclose(m[3], (0, 0, 0, 1), atol=1e-5)
        and np.allclose(m[:3, :3].T @ m[:3, :3], np.eye(3), atol=1e-5)
        and np.linalg.det(m[:3, :3]) > 0,
        "Apply non-rigid scale or shear before export",
    )


def quat(m):
    # Extract the largest quaternion component first, including 180 degree rotations.
    a, b, c = m[:3, :3].diagonal()
    d = np.array([1 + a - b - c, 1 - a + b - c, 1 - a - b + c, 1 + a + b + c])
    q = np.zeros(4)
    i = int(d.argmax())
    q[i] = math.sqrt(d[i]) * 0.5
    if i == 3:
        for j in range(3):
            s, t = (j + 1) % 3, (j + 2) % 3
            q[j] = (m[t, s] - m[s, t]) / (4 * q[i])
    else:
        s, t = (i + 1) % 3, (i + 2) % 3
        q[s] = (m[i, s] + m[s, i]) / (4 * q[i])
        q[t] = (m[i, t] + m[t, i]) / (4 * q[i])
        q[3] = (m[t, s] - m[s, t]) / (4 * q[i])
    return q / np.linalg.norm(q)


def matrix(buf, at, m, packed=(0, 0, 0, 0)):
    for i in range(4):
        struct.pack_into("<3fI", buf, at + i * 16, *m[:3, i], packed[i])


def unpack_matrix(r, at):
    out = np.eye(4)
    out[:3] = r.array(at, "f", 16).reshape(4, 4)[:, :3].T
    return out


def name_index(keys):
    capacity = 32
    while capacity < len(keys) * 1.5:
        capacity *= 2
    table = bytearray(struct.pack("<II", 0xFFFFFFFF, 0) * capacity)
    for h, i in keys:
        j = h % capacity
        while struct.unpack_from("<I", table, j * 8)[0] != 0xFFFFFFFF:
            j = (j + 1) % capacity
        struct.pack_into("<II", table, j * 8, h, i)
    return table, capacity


def shape_index(keys):
    buckets = 1
    while True:
        lists = [[] for _ in range(buckets)]
        for i, k in enumerate(keys):
            lists[(k >> 7) % buckets].append((k, i))
        if max(map(len, lists)) <= 16:
            break
        buckets *= 2
        require(buckets <= 4096, "Collider name hash table overflow")
    data = bytearray()
    for rows in lists:
        data.extend(bytes([k & 127 for k, i in rows]).ljust(16, b"\x80"))
        data.extend(b"".join(struct.pack("<II", k, i) for k, i in rows).ljust(128, b"\0"))
    return data, buckets


def build_bvh(boxes):
    """Preorder BVH with outward quantization and a subtree span on each interior node."""
    low, high = union(boxes)
    low = low - 0.0002
    high = high + 0.0002
    centre = (low + high) / 2
    step = (high - low) / 65534
    rows = []

    def walk(indices):
        index = len(rows)
        b = np.array(union([boxes[i] for i in indices]))
        q = (b - centre) / step
        row = [*np.floor(q[0]), *np.ceil(q[1]), indices[0], 1]
        rows.append(row)
        if len(indices) > 1:
            axis = np.ptp(b, axis=0).argmax()
            indices.sort(key=lambda i: boxes[i][:, axis].mean())
            mid = len(indices) // 2
            walk(indices[:mid])
            walk(indices[mid:])
            row[-2:] = [len(rows) - index, 0]

    walk(list(range(len(boxes))))
    return low, high, centre, step, np.asarray(rows, dtype="<i2")


def physical(c):
    w, y, z = c.half
    if c.kind == 8:
        # In this layout axial inertia is the second lane. The tyre axis is X.
        moment = np.array([z * z / 4 + w * w / 3, z * z / 2, z * z / 4 + w * w / 3])
        return moment, math.pi * z * z * 2 * w, z, w
    a = np.square(c.half)
    if c.triangle_box:
        return (a.sum() - a) / 3, 8 * w * y * z, math.sqrt(a.sum()) * 1.0003 + .04, vehicle_box_mesh.margin(c.half)
    return (a.sum() - a) / 3, 8 * w * y * z, math.sqrt(a.sum()), min(0.04, min(c.half) / 4)


class Chassis:
    def __init__(self, joints, colliders, *, window_maps=False):
        require(
            1 <= len(joints) <= 512 and 1 <= len(colliders) <= 512,
            "Provide 1 to 512 bones and collision shapes",
        )
        self.joints = joints
        self.window_maps = window_maps
        self.ids = {}
        self.keys = []
        self.last = list(range(1, len(joints) + 1))
        self.child = defaultdict(list)
        for i, j in enumerate(joints):
            require(re.fullmatch("[A-Za-z0-9_]{1,63}", j.name), f"Invalid bone name {j.name}")
            require(
                (i == 0 and j.name == "chassis" and j.parent == -1)
                or (i > 0 and 0 <= j.parent < i and self.last[j.parent] == i),
                f"Use one depth-first hierarchy under chassis: {j.name}",
            )
            rigid(j.world)
            if j.limits is not None:
                require(
                    len(j.limits) == 6
                    and np.isfinite(j.limits).all()
                    and all(lo <= hi for lo, hi in zip(j.limits[:3], j.limits[3:])),
                    f"{j.name}: invalid rotation range",
                )
            require(0 <= j.flags <= 65535 and 0 <= j.metadata <= 65535, "Invalid bone flags")
            self.ids[j.name] = i
            self.child[j.parent].append(i)
            self.keys.extend([(joaat(j.name), i), (tag(j.name) if i else 0, i)])
            p = j.parent
            while p >= 0:
                self.last[p] = i + 1
                p = joints[p].parent
        require(
            len(set(k for k, i in self.keys)) == len(self.keys)
            and all(k != 0xFFFFFFFF for k, i in self.keys),
            "Duplicate bone tag. Rename one of the bones",
        )
        require("bodyshell" in self.ids, "Missing bodyshell")
        self.groups = defaultdict(list)
        self.names = name_tree(list(self.ids))
        for c in colliders:
            require(c.bone in self.ids, f"{c.name}: unknown collision bone {c.bone}")
            require(c.surface == "AUTO" or c.surface in SURFACE_IDS, f"{c.name}: unknown collision surface")
            require(
                c.kind in (3, 8) and np.isfinite(c.half).all() and min(c.half) > 0.00001,
                f"{c.name}: expected a solid box or wheel disc",
            )
            require(math.isfinite(c.mass) and c.mass > 0, f"{c.name}: mass must be positive")
            if c.triangle_box:
                # This is a rigid proxy even for fixed glass. The visible windscreen
                # can follow the body cage without mapping the collision vertices.
                require(c.kind == 3 and min(c.half) > vehicle_box_mesh.PAD
                        and ((c.bone.startswith("door_") and c.surface == "BODY")
                             or (c.bone.startswith("window_") and c.surface == "SIDE_GLASS")
                             or (c.bone == "windscreen" and c.surface == "WINDSCREEN")
                             or (c.bone == "windscreen_r" and c.surface == "SIDE_GLASS")),
                        f"{c.name}: triangulated boxes require a door or window, matching surface and thickness > 2 mm")
            require(
                c.kind == 3 or abs(c.half[1] - c.half[2]) < 0.0001,
                f"{c.name}: tyre Y and Z radii must match",
            )
            require(c.name.isascii(), f"{c.name}: use an ASCII collider name")
            rigid(c.world)
            self.groups[c.bone].append(c)
        require("chassis" in self.groups, "Add at least one collision box on chassis")
        # Group zero owns the fragment. Mesh names (e.g. bonnet) may sort before chassis.
        self.groups = {k: self.groups[k] for k in self.ids if k in self.groups}
        self.group_parents = {k: "chassis" for k in self.groups if k != "chassis"}
        if window_maps:
            from .vehicle_windows import group_order

            order, self.group_parents = group_order(self)
            self.groups = {k: self.groups[k] for k in order}
        self.shapes = [c for k in self.groups for c in self.groups[k]]
        self.shape_keys = [joaat(c.name) for c in self.shapes]
        require(len(set(self.shape_keys)) == len(self.shapes), "Duplicate collision name")
        self.boxes = []
        for c in self.shapes:
            w = np.abs(c.world[:3, :3]) @ c.bound_half
            p = c.world[:3, 3]
            self.boxes.append(np.stack([p - w, p + w]))
        self.box = union(self.boxes)

    def bone_fields(self, i):
        joint = self.joints[i]
        flags = (joint.flags & ~0x1008) | (0x1000 if self.child[i] else 0)
        if joint.limits is not None:
            return flags | 8, joint.metadata | 4
        return flags, joint.metadata

    def skeleton(self, v, o):
        n = len(self.joints)
        sk = alloc(v, 128)
        link(v, o + 24, sk)
        index, capacity = name_index(self.keys)
        struct.pack_into("<IIII", v, sk + 16, 1, 0, capacity, len(self.keys))
        link(v, sk + 32, alloc(v, index))
        # Native teardown reads the array count 16 bytes before the first
        # bone. Without this prefix it interprets a name-index bucket as a
        # count and walks past the end when the fragment streams out.
        storage = alloc(v, 16 + 80 * n)
        struct.pack_into("<Q", v, storage, n)
        records = storage + 16
        inv = alloc(v, 64 * n)
        local = alloc(v, 64 * n)
        parents = alloc(v, 2 * n)
        for off, ptr in (
            (40, records),
            (48, inv),
            (56, local),
            (64, parents),
            (72, alloc(v, self.names)),
        ):
            link(v, sk + off, ptr)
        # The sixth count covers flagged joints including wheel markers,
        # even when the fragment contains no rotation constraints.
        mapped = sum(bool(self.bone_fields(i)[1] & 4) for i in range(n))
        struct.pack_into("<6H", v, sk + 108, n, n, n, n, n, mapped)
        for i, j in enumerate(self.joints):
            at = records + 80 * i
            h = joaat(j.name)
            prev = self.joints[j.parent].world if i else np.eye(4)
            m = np.linalg.inv(prev) @ j.world
            struct.pack_into("<4f3fI3f", v, at, *quat(m), *m[:3, 3], h, 1, 1, 1)
            link(v, at + 48, alloc(v, j.name.encode() + b"\0", 1))
            nxt = self.last[i]
            sibling = nxt if nxt < n and self.joints[nxt].parent == j.parent else -1
            struct.pack_into(
                "<HHhhHHHH",
                v,
                at + 64,
                *self.bone_fields(i),
                sibling,
                j.parent,
                i,
                tag(j.name) if i else 0,
                i,
                nxt,
            )
            struct.pack_into("<h", v, parents + 2 * i, j.parent)
            matrix(v, inv + i * 64, np.linalg.inv(j.world))
            matrix(v, local + i * 64, m, (0, 0x40800000, 0xC0400000, h))
        # A Base deformation cage indexes both the old skeleton and individual
        # collider vertices. Rigid output cannot reuse those bindings.
        # High and Mid carry the same layout key even without the Base map.
        if struct.unpack_from("<I", v, o + 200)[0] == 1 and struct.unpack_from("<H", v, o + 256)[0] == 1:
            struct.pack_into("<I", v, o + 200, 0)
            struct.pack_into("<I", v, o + 256, 0)
        for at in (o + 144, 56, 160, 232, 240, 248):
            struct.pack_into("<Q", v, at, 0)
        limited = [j for j in self.joints if j.limits is not None]
        if limited:
            # The translation field ends at +72. The loader still visits an
            # optional array pointer at +80 and a 16-byte name at +88. Keep
            # the full aligned joint header separate from the first angles.
            header = alloc(v, 112)
            link(v, o + 144, header)
            struct.pack_into("<I", v, header + 16, 1)
            struct.pack_into("<II", v, header + 40, len(limited), len(limited))
            records = alloc(v, 48 * len(limited))
            link(v, header + 48, records)
            for i, j in enumerate(limited):
                struct.pack_into(
                    "<4f4fI",
                    v,
                    records + i * 48,
                    *j.limits[:3],
                    -math.pi,
                    *j.limits[3:],
                    math.pi,
                    joaat(j.name),
                )

    def write(self, v):
        r = Resource(v, len(v))
        o, arch = r.ptr(24), r.ptr(16)
        original = r.ptr(32) if r.u(32, "Q") else None
        self.skeleton(v, o)
        groups = list(self.groups)
        ng, n = len(groups), len(self.shapes)
        # Arrays carry independent 64-bit counts in front of their payloads.
        # Groups start 8 bytes into the allocation, children start at +16.
        structure = alloc(v, 8 + 112 * ng) + 8
        children = alloc(v, 16 + 80 * n) + 16
        struct.pack_into("<Q", v, structure - 8, ng)
        struct.pack_into("<Q", v, children - 16, n)
        link(v, 32, structure)
        link(v, 40, children)
        struct.pack_into("<HH", v, 52, ng, n)
        # A fresh group needs explicit limits and force transmission. Zero
        # health, zero thresholds and index 0 are not neutral defaults.
        cursor = 0
        for i, k in enumerate(groups):
            pos = structure + i * 112
            stop = cursor + len(self.groups[k])
            dependents = [j for j, child in enumerate(groups) if self.group_parents.get(child) == k]
            parent = groups.index(self.group_parents[k]) if i else 65535
            struct.pack_into("<I", v, pos + 8, joaat(k))
            struct.pack_into(
                "<9H",
                v,
                pos + 16,
                self.ids[k],
                0,
                dependents[0] if dependents else 65535,
                parent,
                len(dependents),
                cursor,
                stop,
                stop,
                stop,
            )
            if original is not None:
                v[pos + 34 : pos + 112] = v[original + 34 : original + 112]
            else:
                struct.pack_into("<3H", v, pos + 34, 65535, 65535, 65535)
                # Strength, force transmission, disappearance, minimum force
                # and damage health. No directional tuning is inherited.
                struct.pack_into("<6e", v, pos + 40, 100, .25, .25, 0, 100, 1000)
                struct.pack_into("<2e", v, pos + 56, 1, .5)
                struct.pack_into("<5e", v, pos + 64, -1, -1, 0, -1, -1)
                struct.pack_into("<11e", v, pos + 74, *([1] * 11))
                struct.pack_into("<H4xe", v, pos + 96, 65535, 100)
                struct.pack_into("<3e", v, pos + 106, 1, 1, 1)
            struct.pack_into("<H", v, pos + 104, i)
            cursor = stop
        comp = alloc(v, 176)
        link(v, arch + 32, comp)
        xforms = alloc(v, 64 * n)
        link(v, comp + 120, xforms)
        link(v, comp + 128, xforms)
        masks = alloc(v, 16 * n)
        link(v, comp + 136, masks)
        struct.pack_into("<HHI", v, comp + 152, n, n, 7)
        lookup = alloc(v, 16)
        buckets, nb = shape_index(self.shape_keys)
        struct.pack_into("<II", v, lookup, nb, n)
        link(v, lookup + 8, alloc(v, buckets))
        link(v, comp + 144, lookup)
        bounds = []
        tensors = []
        volumes = []
        for i, c in enumerate(self.shapes):
            a = children + i * 80
            bone = self.joints[self.ids[c.bone]]
            local = np.linalg.inv(bone.world) @ c.world
            b = alloc(v, vehicle_box_mesh.SIZE if c.triangle_box else 128)
            bounds.append(b)
            moments, volume, radius, margin = physical(c)
            volumes.append(volume)
            struct.pack_into("<4f3f", v, a, *quat(local), *local[:3, 3])
            struct.pack_into("<4f", v, a + 32, *(moments * c.mass), c.mass)
            link(v, a + 48, b)
            struct.pack_into("<IIQHH", v, a + 56, 0x3E, 0, 0x2007F33E40, groups.index(c.bone), i)
            v[masks + i * 16 : masks + i * 16 + 16] = v[a + 56 : a + 72]
            flags = 0x43 if c.triangle_box else 1
            struct.pack_into("<BBHfI", v, b + 16, c.bound_kind, flags, i, radius, self.shape_keys[i])
            struct.pack_into("<3ff3fI", v, b + 32, *c.bound_half, margin, *(-np.array(c.bound_half)), 2)
            if c.triangle_box:
                vehicle_box_mesh.write(v, b, c.half, margin, self.contact_word(c))
            else:
                struct.pack_into("<I", v, b + 76, self.contact_word(c))
            struct.pack_into("<4f", v, b + 96, *moments, volume)
            matrix(v, xforms + i * 64, c.world, (0, 0x40800000, 0xC0400000, joaat("chassis")))
            rot = c.world[:3, :3]
            # The stored tyre diagonal is already in native lane order.
            tensors.append((rot**2) @ moments)
        link(v, comp + 112, alloc(v, pointers(bounds)))
        l, h, centre, step, nodes = build_bvh(self.boxes)
        mass = sum(c.mass for c in self.shapes)
        cg = sum(c.mass * c.world[:3, 3] for c in self.shapes) / mass
        inertia = np.zeros(3)
        for t, c in zip(tensors, self.shapes):
            d = (c.world[:3, 3] - cg) ** 2
            inertia += c.mass * (t + d.sum() - d)
        require(np.all(inertia > 0), "Zero moment of inertia")
        struct.pack_into("<If", v, comp + 16, 0x106, np.linalg.norm(h - l) * 0.5)
        struct.pack_into("<3ff3fI", v, comp + 32, *h, float(step.sum() / 3), *l, 2)
        struct.pack_into("<3f", v, comp + 64, *centre)
        struct.pack_into("<3f", v, comp + 80, *cg)
        struct.pack_into("<4f", v, comp + 96, *(inertia / mass), math.fsum(volumes))
        struct.pack_into("<3fI", v, 96, *cg, joaat("chassis") - 1)
        struct.pack_into("<4f4f", v, arch + 64, *inertia, mass, *(1 / inertia), 1 / mass)
        bvh = alloc(v, 112)
        link(v, comp + 160, bvh)
        for j, vec in enumerate((l, h, centre, 1 / step, step)):
            struct.pack_into("<3f", v, bvh + 16 * j, *vec)
        struct.pack_into("<I", v, bvh + 12, 2)
        link(v, bvh + 80, alloc(v, nodes.tobytes()))
        struct.pack_into("<II", v, bvh + 88, len(nodes), len(nodes))
        self.verify(Resource(v, len(v)))

    def contact_word(self, shape):
        if self.window_maps and shape.surface in ("SIDE_GLASS", "WINDSCREEN"):
            return 0x84000000 | shape.surface_id
        return shape.surface_id

    def verify(self, r, grid=None):
        p, u = r.ptr, r.u
        if grid is None:
            require(not u(160, "Q") and not u(232, "Q"), "Stale deformation bindings on authored rigid fragment")
        else:
            grid.verify(r, self)
        o = p(24)
        sk = p(o + 24)
        bones = r.skeleton(o)
        require(len(bones) == len(self.joints), "Bone count mismatch")
        start = p(sk + 72)
        require(read_names(r.data[start : start + len(self.names)]) == self.ids, "Name lookup failed")
        index = p(sk + 32)
        records = p(sk + 40)
        require(
            records - 16 >= index + 8 * u(sk + 24)
            and records + 80 * len(bones) <= r.end
            and u(records - 16, "Q") == len(bones)
            and u(records - 8, "Q") == 0,
            "Invalid bone array allocation count",
        )
        actual = {
            (u(index + 8 * i), u(index + 8 * i + 4))
            for i in range(u(sk + 24))
            if u(index + 8 * i) != 0xFFFFFFFF
        }
        require(actual == set(self.keys), "Invalid bone hash table")
        limits = rotations(r, o)
        expected = {joaat(j.name): j.limits for j in self.joints if j.limits is not None}
        if expected:
            header = p(o + 144)
            require(
                p(header + 48) >= header + 112
                and not any(r.data[header + 72 : header + 104]),
                "Rotation data overlaps joint header or reserved links",
            )
        require(
            limits.keys() == expected.keys()
            and all(np.allclose(limits[k], v) for k, v in expected.items()),
            "Rotation limits mismatch",
        )
        require(
            u(sk + 118, "H") == sum(bool(u(records + i * 80 + 66, "H") & 4) for i in range(len(bones))),
            "Invalid skeleton metadata count",
        )
        worlds = []
        for i, (j, bone) in enumerate(zip(self.joints, bones)):
            record = p(sk + 40) + i * 80
            require(
                u(record + 28) == joaat(j.name)
                and u(record + 74, "H") == (tag(j.name) if i else 0)
                and (u(record + 64, "H"), u(record + 66, "H")) == self.bone_fields(i)
                and bool(u(record + 64, "H") & 8) == (joaat(j.name) in limits),
                f"Invalid bone identity or flags: {j.name}",
            )
            require(
                bone[:2] == (j.name, j.parent) and u(p(sk + 64) + 2 * i, "h") == j.parent,
                "Invalid bone hierarchy",
            )
            m = unpack_matrix(r, p(sk + 56) + 64 * i)
            w = worlds[j.parent] @ m if i else m
            worlds.append(w)
            require(
                np.allclose(w, j.world, atol=0.00005)
                and np.allclose(w @ unpack_matrix(r, p(sk + 48) + 64 * i), np.eye(4), atol=0.0001),
                "Invalid rest pose",
            )
        arch = p(16)
        comp = p(arch + 32)
        groups, children = p(32), p(40)
        require(
            groups >= 8 and groups % 16 == 8
            and children >= 16 and children % 16 == 0
            and groups + 112 * len(self.groups) <= children - 16
            and children + 80 * len(self.shapes) <= r.end
            and u(groups - 8, "Q") == u(52, "H") == len(self.groups)
            and u(children - 16, "Q") == u(54, "H") == len(self.shapes)
            and u(children - 8, "Q") == 0,
            "Invalid physics allocation header or span",
        )
        require(u(p(32) + 16, "H") == 0 and u(p(32) + 8) == joaat("chassis"), "Invalid chassis group")
        require(u(54, "H") == u(comp + 152, "H") == len(self.shapes), "Child count mismatch")
        # Reconstruct the aggregate from the serialized children, independently
        # of the padded BVH bounds. Authored boxes and discs are centred locally.
        masses = [u(p(40) + i * 80 + 44, "f") for i in range(len(self.shapes))]
        mass = math.fsum(masses)
        require(math.isfinite(mass) and mass > 0, "Invalid collision mass")
        centres = [r.array(p(comp + 120) + i * 64 + 48, "f", 3).astype(float) for i in range(len(masses))]
        cg = np.average(centres, axis=0, weights=masses)
        inertia = np.zeros(3)
        volumes = []
        for i, c in enumerate(self.shapes):
            a = p(40) + i * 80
            b = p(a + 48)
            group_index = u(a + 72, "H")
            require(group_index < len(self.groups), "Invalid collision group index")
            contact = vehicle_box_mesh.material(r, b) if c.triangle_box else u(b + 76)
            require(contact == self.contact_word(c), f"Incorrect collision surface: {c.name}")
            group = groups + group_index * 112
            x = unpack_matrix(r, p(comp + 120) + i * 64)
            moments, volume, radius, margin = physical(c)
            if c.triangle_box:
                vehicle_box_mesh.verify(r, b, c.half, margin)
            diagonal = r.array(a + 32, "f", 3).astype(float)
            require(
                np.allclose(r.array(b + 96, "f", 4), [*moments, volume], atol=0)
                and np.isclose(u(b + 20, "f"), radius, atol=0)
                and np.isclose(u(b + 44, "f"), margin, atol=0)
                and np.allclose(diagonal, moments * c.mass, atol=0),
                f"Invalid bound physics: {c.name}",
            )
            volumes.append(u(b + 108, "f"))
            rot = x[:3, :3]
            offset = x[:3, 3] - cg
            inertia += np.diag(rot @ np.diag(diagonal) @ rot.T)
            inertia += masses[i] * (np.dot(offset, offset) - offset**2)
            require(
                u(group + 16, "H") == self.ids[c.bone]
                and u(group + 26, "H") <= i < u(group + 28, "H")
                and p(p(comp + 112) + 8 * i) == b
                and u(a + 74, "H") == i
                and u(b + 16, "B") == c.bound_kind and u(b + 18, "H") == i
                and np.allclose(x, c.world, atol=0.00001)
                and np.allclose(r.array(b + 32, "f", 3), c.bound_half)
                and np.allclose(r.array(b + 48, "f", 3), -np.asarray(c.bound_half))
                and np.isclose(u(a + 44, "f"), c.mass),
                "Invalid shape or binding",
            )
        require(
            np.all(inertia > 0)
            and np.allclose(r.array(comp + 80, "f", 3), cg, atol=1e-5)
            and np.allclose(r.array(comp + 96, "f", 4), [*(inertia / mass), math.fsum(volumes)], atol=0)
            and np.allclose(r.array(arch + 64, "f", 4), [*inertia, mass], atol=0)
            and np.allclose(r.array(arch + 80, "f", 4), [*(1 / inertia), 1 / mass], atol=0),
            "Invalid composite physics",
        )
        bvh = p(comp + 160)
        # A recursive closure outlives this call. Never pin the growable ZFT buffer.
        entries = r.array(p(bvh + 80), "h", 8 * u(bvh + 88)).copy().reshape(-1, 8)
        origin = r.array(bvh + 32, "f", 3).copy()
        step = r.array(bvh + 64, "f", 3).copy()
        seen = []

        def visit(i):
            row = entries[i]
            if row[7]:
                seen.append(int(row[6]))
                box = self.boxes[row[6]]
                stop = i + 1
            else:
                first, j = visit(i + 1)
                second, stop = visit(j)
                require(stop == i + row[6], "Invalid collision subtree")
                box = union([first, second])
            require(
                np.all(origin + row[:3] * step <= box[0] + 1e-5)
                and np.all(origin + row[3:6] * step >= box[1] - 1e-5),
                "Clipped collider",
            )
            return box, stop

        require(
            visit(0)[1] == len(entries) and sorted(seen) == list(range(len(self.shapes))),
            "Invalid collision tree",
        )

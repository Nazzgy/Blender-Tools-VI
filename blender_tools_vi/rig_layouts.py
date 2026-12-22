"""Build a compact, editable rig from measured stock joint chains, without copying render assets."""

from dataclasses import dataclass
from pathlib import Path
import re
import numpy as np
from . import archive
from .geometry import Resource
from .profiles import joaat
from .vehicle_rig import Chassis, Collider, Joint, rotations, tag, unpack_matrix
from .vehicle_writer import require, read_resource

WHEELS = frozenset(
    f"wheel_{side}{axle}{suffix}"
    for side in "lr"
    for axle in ("f", "r", "m", "m1", "m2", "m3")
    for suffix in ("", "_inr")
)
DOOR = re.compile(r"door_[dp]side_[fr]")
SEAT = re.compile(r"seat_([dp]side_)?[fr][0-9]*")
EXHAUST = ("exhaust", "exhaust_2", "exhaust_3", "exhaust_4")
BODY = ("chassis", "chassis_dummy", "bodyshell", "chassis_lowlod")
MECHANICAL = ("fuel_tank", "engine", "wheel_lr_drive", "wheel_lf_drive", "overheat", "dashglow")
CONTROLS = ("steeringwheel", "handlebars")
OUTLET_SIDES = {"LEFT": "L", "RIGHT": "R", "BOTH": "LR", "NONE": ""}


def outlet_side(x):
    return "L" if x < -0.001 else "R" if x > 0.001 else "C"


def select_outlets(positions, side):
    """Keep the original IDs even on models with multiple outlets on one side."""
    if side == "AUTO":
        return list(positions)
    require(side in OUTLET_SIDES, "Invalid exhaust selection")
    wanted = OUTLET_SIDES[side]
    require(
        set(wanted) <= {outlet_side(x) for x in positions.values()},
        "The reference lacks this exhaust side. Use Basic or another layout",
    )
    return [k for k, x in positions.items() if outlet_side(x) in wanted]


@dataclass(frozen=True)
class Layout:
    family: str
    category: str
    axles: int
    doors: int
    seats: int
    controls: str = "Left"
    bonnet: bool = True
    boot: bool = True
    outlets: str = ""

    @property
    def archive(self):
        return "levels.rpf/levels/americas/vehicles/vehicles_" + self.category + ".rpf"


LAYOUTS = {
    "primo": Layout("CAR", "cars_sedan", 2, 4, 4, outlets="LR"),
    "banshee": Layout("CAR", "cars_sport", 2, 2, 2, outlets="LR"),
    "infernus2": Layout("CAR", "cars_sport-classic", 2, 2, 2, outlets="LR"),
    "windsor2": Layout("CAR", "cars_luxury", 2, 2, 4, outlets="LLRR"),
    "granger": Layout("SUV", "cars_suv", 2, 4, 4, outlets="LR"),
    "hellion": Layout("SUV", "cars_suv", 2, 2, 2, outlets="L"),
    "bison1800": Layout("PICKUP", "cars_pickup", 2, 4, 4, boot=False, outlets="LR"),
    "bison900": Layout("PICKUP", "cars_pickup", 2, 2, 2, boot=False, outlets="LR"),
    "ganado": Layout("PICKUP", "cars_pickup", 2, 2, 6, outlets="LR"),
    "riataclassic": Layout("PICKUP", "cars_pickup", 2, 2, 2, outlets="R"),
    "burrito": Layout("VAN", "vans", 2, 4, 6, boot=False, outlets="R"),
    "journey": Layout("VAN", "vans", 2, 3, 6, "Left", False, False, outlets="R"),
    "benson": Layout("TRUCK", "trucks", 2, 2, 2, boot=False, outlets="R"),
    "biff": Layout("TRUCK", "trucks", 3, 2, 2, boot=False, outlets="LR"),
    "hauler": Layout("TRUCK", "trucks", 3, 2, 2, "Left", False, False, outlets="LR"),
    "bus2": Layout("BUS", "bus", 2, 4, 4, outlets="L"),
    "coach": Layout("BUS", "bus", 3, 1, 10, bonnet=False, outlets="L"),
    "carbonrs": Layout("MOTORBIKE", "motorbikes", 2, 0, 2, "Bars", False, False, outlets="LR"),
    "fcr": Layout("MOTORBIKE", "motorbikes", 2, 0, 1, "Bars", False, False, outlets="RR"),
    "bmx": Layout("BICYCLE", "bicycles-scooters-mobility", 2, 0, 2, "Bars", False, False),
    "cruiser": Layout("BICYCLE", "bicycles-scooters-mobility", 2, 0, 1, "Bars", False, False),
    "blazer4": Layout("QUAD", "quads", 2, 0, 2, "Bars", False, False, outlets="R"),
    "verus": Layout("QUAD", "quads", 2, 0, 1, "Bars", False, False, outlets="C"),
    "trailerfuel": Layout("TRAILER", "trailers", 1, 0, 0, "None", False, False),
    "trailerfood": Layout("TRAILER", "trailers", 2, 0, 0, "None", False, False),
    "freighttrailer": Layout("TRAILER", "trailers", 3, 0, 0, "None", False, False),
    "dinghy": Layout("BOAT", "boats_small", 0, 0, 4, "Left", False, False),
    "squalo": Layout("BOAT", "boats_speed", 0, 0, 3, "Right", False, False),
    "blade500": Layout("BOAT", "boats_speed", 0, 2, 4, "Right", False, False),
}


def read_layout(
    r,
    layout,
    front_doors=True,
    rear_doors=True,
    bonnet=True,
    boot=True,
    seats=-1,
    wheel_span=0,
    track_width=0,
    exhaust_side="AUTO",
):
    p, u = r.ptr, r.u
    o = p(24)
    sk = p(o + 24)
    records = p(sk + 40)
    rows = r.skeleton(o)
    names = [row[0] for row in rows]
    require(
        names and names[0] == "chassis" and "bodyshell" in names and len(set(names)) == len(names),
        "Unrecognised skeleton",
    )
    worlds = []
    for i, (_, parent, *_) in enumerate(rows):
        require((i == 0 and parent == -1) or 0 <= parent < i, "Invalid parent chain")
        local = unpack_matrix(r, p(sk + 56) + 64 * i)
        worlds.append(worlds[parent] @ local if i else local)
    ids = dict(zip(names, range(len(names))))
    wheels = WHEELS.intersection(names)
    doors = {k for k in names if DOOR.fullmatch(k)}
    markers = sorted((k for k in names if SEAT.fullmatch(k)), key=lambda k: (k.split("_")[-1], k))
    outlets = {k: worlds[ids[k]][0, 3] for k in EXHAUST if k in ids}
    require(
        "".join(outlet_side(x) for x in outlets.values()) == layout.outlets,
        "Source exhaust layout differs from the measured reference",
    )
    steering = "Bars" if "handlebars" in ids else "None"
    if "steeringwheel" in ids:
        x = worlds[ids["steeringwheel"]][0, 3]
        steering = "Left" if x < -0.1 else "Right" if x > 0.1 else "Centre"
    require(
        (len(doors), len(markers), steering, "bonnet" in ids, "boot" in ids)
        == (layout.doors, layout.seats, layout.controls, layout.bonnet, layout.boot),
        "Source does not match the reference layout",
    )
    require(-1 <= seats <= len(markers), "Seat count exceeds the selected layout")
    left = sorted(
        (k for k in wheels if k.startswith("wheel_l") and not k.endswith("_inr")),
        key=lambda k: worlds[ids[k]][1, 3],
    )
    single = layout.family in ("MOTORBIKE", "BICYCLE")
    require(
        len(left) == layout.axles
        and all(worlds[ids[b]][1, 3] - worlds[ids[a]][1, 3] > 0.1 for a, b in zip(left, left[1:])),
        "Unexpected axle positions",
    )
    for k in wheels:
        pos = worlds[ids[k]][:3, 3]
        if single:
            require(abs(pos[0]) < 0.05 and k in ("wheel_lf", "wheel_lr"), "Expected centreline wheels")
        else:
            opposite = "wheel_" + ("r" if k[6] == "l" else "l") + k[7:]
            require(
                opposite in wheels
                and abs(pos[1] - worlds[ids[opposite]][1, 3]) < 0.05
                and (pos[0] < 0 if k[6] == "l" else pos[0] > 0),
                "Unmatched wheel pair",
            )
    scale = np.ones(3)
    if wheel_span:
        require(len(left) > 1, "Need two axles for wheelbase")
        scale[1] = wheel_span / (worlds[ids[left[-1]]][1, 3] - worlds[ids[left[0]]][1, 3])
    if track_width:
        require(left and not single, "Need paired wheels for track")
        key = left[-1]
        scale[0] = track_width / (
            worlds[ids[key.replace("wheel_l", "wheel_r")]][0, 3] - worlds[ids[key]][0, 3]
        )
    require(
        "chassis_dummy" in ids and rows[ids["chassis_dummy"]][1] == 0, "Missing chassis reference marker"
    )
    selected = {"chassis_dummy", "bodyshell", *wheels, *markers[: None if seats == -1 else seats]}
    selected.update(k for k in doors if (front_doors if k.endswith("_f") else rear_doors))
    selected.update(k for k in BODY + MECHANICAL + CONTROLS if k in ids)
    selected.update(select_outlets(outlets, exhaust_side))
    if bonnet and layout.bonnet:
        selected.update({"bonnet", "bonnet_mesh", "bonnetmesh"} & ids.keys())
    if boot and layout.boot:
        selected.update({"boot", "boot_mesh", "bootmesh", "tailgate_lower_bone"} & ids.keys())
    ranges = rotations(r, o)
    require(
        all(joaat(k) in ranges for k in doors | ({"boot", "bonnet"} & ids.keys())),
        "Missing hinge rotation data",
    )
    if u(o + 144, "Q"):
        require(not u(p(o + 144) + 56, "H"), "Sliding joints require manual rigging")
    keep = set()
    for k in selected:
        i = ids[k]
        while i >= 0 and i not in keep:
            keep.add(i)
            i = rows[i][1]
    joints = []
    indices = {}
    for i in sorted(keep):
        k, parent = rows[i][:2]
        at = records + 80 * i
        require(
            u(at + 28) == joaat(k) and u(at + 74, "H") == (tag(k) if i else 0),
            f"Incompatible joint ID on {k}",
        )
        indices[i] = len(joints)
        world = worlds[i].copy()
        world[:3, 3] *= scale
        joints.append(
            Joint(
                k, indices.get(parent, -1), world, ranges.get(joaat(k)), u(at + 64, "H"), u(at + 66, "H")
            )
        )
    return Chassis(joints, proxies(r, names, indices, joints, scale, wheels, doors))


def proxies(r, names, indices, joints, scale, wheels, doors):
    """Approximate selected panel hulls by oriented boxes. Preserve disc centres and sizes."""
    p, u = r.ptr, r.u
    transforms = p(p(p(16) + 32) + 120)
    shapes = []
    found = set()
    for gi in range(u(52, "H")):
        group = p(32) + 112 * gi
        i = u(group + 16, "H")
        if i not in indices:
            continue
        k = names[i]
        if k not in wheels | doors | {"chassis", "bonnet", "boot"}:
            continue
        require(u(group + 8) == joaat(k), "Collision link mismatch")
        start, end = u(group + 26, "H"), u(group + 28, "H")
        require(start <= end <= u(54, "H"), "Invalid collision range")
        for j in range(start, end):
            child = p(40) + 80 * j
            index = u(child + 74, "H")
            if index == 65535:
                continue
            bound = p(child + 48)
            kind = u(bound + 16, "B")
            mass = u(child + 44, "f")
            if k in wheels:
                require(kind == 8 and k not in found, f"Invalid wheel disc on {k}")
                found.add(k)
                world = np.eye(4)
                world[:3, 3] = joints[indices[i]].world[:3, 3]
                half = r.array(bound + 32, "f", 3).copy()
            elif kind in (3, 4):
                world = unpack_matrix(r, transforms + 64 * index)
                hi = r.array(bound + 32, "f", 3)
                lo = r.array(bound + 48, "f", 3)
                world[:3, 3] = (world[:3, 3] + world[:3, :3] @ ((hi + lo) / 2)) * scale
                half = (hi - lo) * 0.5 * np.linalg.norm(scale[:, None] * world[:3, :3], axis=0)
                kind = 3
            else:
                continue
            shapes.append(Collider(f"VI_{k}_{j}", k, kind, world, tuple(half), mass))
    require(found == wheels, "Missing tyre collision")
    return shapes


def generate(folder, reference, **options):
    layout = LAYOUTS[reference]
    root = Path(folder)
    require(folder and root.is_dir(), "Choose a game folder or extracted reference ZFT folder")
    loose = (root / (reference + "_hi.zft")).is_file()
    lib = None if loose else archive.library(root)
    result = None
    for suffix in ("_hi", "_mid", ""):
        stem = reference + suffix
        r = (
            read_resource((root / (stem + ".zft")).read_bytes())
            if loose
            else Resource(*lib.read(layout.archive, stem, "zft"))
        )
        current = read_layout(r, layout, **options)
        if result is None:
            result = current
            continue
        require(
            current.ids == result.ids
            and all(
                a.parent == b.parent
                and a.limits == b.limits
                and a.flags == b.flags
                and a.metadata == b.metadata
                and np.allclose(a.world, b.world, atol=1e-5)
                for a, b in zip(current.joints, result.joints)
            )
            and [(c.bone, c.kind) for c in current.shapes] == [(c.bone, c.kind) for c in result.shapes],
            f"Inconsistent reference in {stem}.zft",
        )
    return result

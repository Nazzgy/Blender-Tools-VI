"""Vehicle LOD profiles decoded from PSO vehicle metadata."""
from bisect import bisect_right


ARCHIVE = "packs.rpf/packs/base/data/vehicles/vehicle_metadata.rpf"
LEVELS = ("High", "Mid", "Low", "Base")


def joaat(name):
    h = 0
    for byte in name.lower().encode("ascii"):
        h = (h + byte) * 1025 & 0xFFFFFFFF
        h ^= h >> 6
    h = h * 9 & 0xFFFFFFFF
    return (h ^ (h >> 11)) * 32769 & 0xFFFFFFFF


NAMES = {joaat(name): name for name in ("default", "lod_dist_car_small", "lod_dist_car_large")}


def read(info, shared):
    row, fields = next(info.rows(0xE59AA857))
    key = info.val(row+fields[0xAE0171D0]) or joaat("default")
    profiles = {}
    for p, fields in shared.rows(0x75504C87):
        profile = shared.val(p+fields[0xE6E17F14])
        groups = [shared.values(q, "i") for q in shared.array(p+fields[0x7C95B21E],16)]
        if list(map(len,groups)) != [1,2,1]:
            continue
        a,b,c,end = sum(groups,[])
        if 0 < a < b < c and end == -1:
            profiles[profile] = a,b,c
    if key not in profiles:
        raise ValueError("Unknown LOD profile")
    options = {name:profiles[h] for name in ("SMALL","LARGE")
               if (h:=joaat("lod_dist_car_"+name)) in profiles}
    return NAMES.get(key,f"{key:08X}"), profiles[key], options


def choose(distance, limits):
    return LEVELS[bisect_right(limits, distance)]

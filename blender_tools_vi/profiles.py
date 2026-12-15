"""Vehicle LOD profiles decoded from PSO vehicle metadata."""
from bisect import bisect_right
from xml.etree import ElementTree as ET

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


def identifier(text):
    text = text.strip()
    return int(text, 16) if text.lower().startswith("0x") else joaat(text)


def parse(vehicle_xml, profiles_xml):
    refs = ET.fromstring(vehicle_xml).findall(".//_0xAE0171D0")
    if len(refs) != 1 or not refs[0].text:
        raise ValueError("Missing or ambiguous vehicle LOD reference")
    key = identifier(refs[0].text) or joaat("default")
    return resolve(key, profiles_xml)


def resolve(key, profiles_xml):
    for item in ET.fromstring(profiles_xml).iter("Item"):
        name = item.findtext("name")
        if not name or identifier(name) != key:
            continue
        groups = []
        for group in item.findall("_0x7C95B21E/Item"):
            distances = group.find("_0xCF2C3446")
            if distances is None:
                distances = group.find("distances")
            if distances is None:
                raise ValueError("Missing distance list")
            groups.append([int(x.text or "") for x in distances.findall("Item")])
        if list(map(len, groups)) != [1, 2, 1]:
            raise ValueError("Unsupported LOD layout")
        a, b, c, end = sum(groups, [])
        if not 0 < a < b < c or end != -1:
            raise ValueError("Invalid vehicle LOD distances")
        return NAMES.get(key, name), (a, b, c)
    raise ValueError(f"Unknown LOD profile 0x{key:08X}")


def read(root, tool, stem, folder, command):
    def convert(relative):
        folder_path = folder / relative.split("/")[-1]
        folder_path.mkdir()
        command(tool, "convert", str(root / ARCHIVE / relative), "-o", str(folder_path))
        files = list(folder_path.rglob("*.xml"))
        if len(files) != 1:
            raise ValueError(f"Missing XML for {relative}")
        return files[0].read_bytes()

    vehicle = convert(f"{stem}/vehicleinfo.zmt")
    xml = convert("_common/assetlods.zmt")
    name, limits = parse(vehicle, xml)
    options = {}
    for key in ("SMALL", "LARGE"):
        try:
            options[key] = resolve(joaat("lod_dist_car_" + key.lower()), xml)[1]
        except ValueError:
            continue
    return name, limits, options


def choose(distance, limits):
    return LEVELS[bisect_right(limits, distance)]

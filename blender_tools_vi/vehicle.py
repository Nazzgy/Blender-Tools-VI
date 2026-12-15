"""Read SixNG vehicle configuration data and convert an indexed car."""
import json
import mmap
import os
import struct
import re
import subprocess


def parameters(part, coats):
    coat = coats.get(f"{part.get('coat', 0):08x}", {})
    weight = coat.get("clear_coat_intensity", 0) if coat.get("use_clear_coat") else 0
    metal, rough = part.get("metal", [0, 0]), part.get("rough", [0.5, 0.5])
    return ((metal[0], rough[0], 0), (metal[1], rough[1], 0),
            (weight, coat.get("clear_coat_roughness", 0.1), 0))


def read_tables(work, model_key, config_key, names):
    # Limit allocations to referenced records in SixNG's compact format 26 cache.
    with (work / "index/vehicle_parts.json").open("rb") as stream, mmap.mmap(
            stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        def entry(key, start, end, size):
            token = json.dumps(key).encode() + b":"
            index = data.find(token, start, end)
            if index < 0:
                return None
            pos = index + len(token)
            return json.JSONDecoder().raw_decode(data[pos:pos+size].decode("utf8", "ignore"))[0]

        configs = data.find(b'"config_sets":')
        if configs < 0:
            raise ValueError("Unsupported vehicle_parts.json. Rebuild with SixNG 0.49.0")
        choices = entry(model_key, configs, data.find(b'"part_owner":'), 1024*1024) or {}
        selected = choices.get(config_key)
        coats = entry("coats", configs, len(data), 2*1024*1024) or {}
        tables = {}
        for name in names:
            key = selected if selected and selected.split("#")[0] == name else name
            parts = entry(key, 0, configs, 512*1024)
            if parts and len(parts) == 256:
                tables[name] = [parameters(p, coats) for p in parts]
        return tables


def convert(tool, work, root, stem, config, folder):
    if not re.fullmatch(r"[a-zA-Z0-9_]+", stem):
        raise ValueError("Select a named vehicle model")
    catalog = work / "vehicles/vehicles.json"
    if not tool.is_file() or not catalog.is_file() or not (work / "index/vehicle_parts.json").is_file():
        raise ValueError("Configure SixNG and its indexed work folder in add-on preferences")
    output = folder / (stem + ".glb")
    result = subprocess.run(
        [tool, "vehicle", stem, "--game", root, "--work", work, "--data", catalog,
         "--lod", "all", "--config", str(config), "-o", output, "--quiet"],
        capture_output=True, timeout=600, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise ValueError((result.stderr or result.stdout).decode("utf8", "replace")[-350:])
    files = [output] + [folder / f"{stem}_lod{i}.glb" for i in range(1, 4)]
    if not all(file.is_file() for file in files):
        raise ValueError("Incomplete configured vehicle. Use the standard import instead")
    return files


def metadata(glb):
    with glb.open("rb") as stream:
        magic, version, _, size, kind = struct.unpack("<4sIII4s", stream.read(20))
        if magic != b"glTF" or version != 2 or kind != b"JSON" or size > 64 << 20:
            raise ValueError("Invalid vehicle GLB")
        return json.loads(stream.read(size))["scenes"][0]["extras"]

"""Read-only vicerpf adapter. No Blender imports or shell commands."""
from dataclasses import dataclass
import json
import re
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


DEFAULT = Path(os.environ.get("BTVI_CLI") or shutil.which("vicerpf") or "vicerpf.exe")


@dataclass(frozen=True)
class Entry:
    path: str
    size: int
    kind: str
    digest: str = ""


def order_rows(rows, mode, reverse, term=""):
    def natural(text):
        return tuple(int(t) if t.isdecimal() else t for t in re.split(r"(\d+)", text.casefold()))

    def key(row):
        name = row.path.rsplit("/", 1)[-1].casefold()
        prefix = ()
        if mode == "TYPE":
            prefix = (row.kind,)
        elif mode == "SIZE":
            prefix = (row.size,)
        elif mode == "PATH":
            prefix = (natural(row.path),)
        elif term:
            best = [term, term + "_hi.zft", term + "_mid.zft", term + ".zft"]
            prefix = (best.index(name) if name in best else 4 if name.startswith(term) else 5,)
        return (*prefix, natural(name), row.path)

    return sorted(rows, key=key, reverse=reverse)


def find_all(root, tool, term):
    if len(term) < 3 or "*" in term or "?" in term:
        raise ValueError("Enter at least 3 characters without wildcards")
    data = command(tool, "--json", "find", str(root), "*" + term + "*")
    if data.count(b"\n") > 20000:
        raise ValueError("Over 20,000 matches. Enter a more specific name")
    rows = []
    for line in data.splitlines():
        path = safe_path(json.loads(line)["path"])
        rows.append(Entry(path, -1, Path(path).suffix[1:].lower()))
    return rows


def split_result(path):
    parts = safe_path(path).split(".rpf/")
    return [part + ".rpf" for part in parts[:-1]], parts[-1]


def discover(root):
    if not root.is_dir():
        raise ValueError("Select the game directory")
    for path in sorted(root.rglob("*.[rR][pP][fF]")):
        if path.is_file() and path.resolve().is_relative_to(root.resolve()):
            with path.open("rb") as stream:
                header = stream.read(64)
            if len(header) == 64 and header.startswith(b"9FPR"):
                yield path


def safe_path(name):
    name = name.replace("\\", "/")
    if ":" in name or any(part in ("", ".", "..") for part in name.split("/")):
        raise ValueError("Invalid archive path")
    return name


def command(tool, *args, output=subprocess.PIPE, optional_slot=False):
    if not tool.is_file() or not tool.is_absolute():
        raise ValueError("Select the vicerpf executable in add-on preferences")
    names = tool.parent / "names.txt"
    flags = ["--names", str(names)] if names.is_file() else []
    result = subprocess.run(
        [str(tool), *flags, *args], stdout=output, stderr=subprocess.PIPE,
        env=dict(os.environ, BTVI_MODEL_SLOT="1" if optional_slot else "0"),
        timeout=180, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if optional_slot and b"BTVI_NO_SECOND_LOD" in result.stderr.splitlines() and not result.returncode:
        return None
    if result.returncode:
        raise ValueError(result.stderr.decode("utf8", "replace").strip()[-400:]
                         or "vicerpf failed")
    return result.stdout


def listing(root, location, tool):
    if not location:
        return [Entry(p.relative_to(root).as_posix(), p.stat().st_size, "rpf")
                for p in discover(root)]
    location = safe_path(location)
    data = command(tool, "--json", "ls", str(root / location))
    rows = []
    for line in data.splitlines():
        obj = json.loads(line)
        path = safe_path(obj["path"]).rpartition(".rpf/")[2]
        rows.append(Entry(path, int(obj["size"]), obj["type"] or "", obj["hash"]))
    return sorted(rows, key=lambda e: (e.kind != "rpf", e.path.casefold()))


def save(stream, target, expected):
    with target.open("xb") as out:
        try:
            shutil.copyfileobj(stream, out, length=1024 * 1024)
            if out.tell() != expected:
                raise ValueError("Unexpected decoded size")
            out.flush()
        except BaseException:
            out.close()
            target.unlink(missing_ok=True)
            raise


def extract(root, location, row, folder, tool):
    if not location or row.kind == "rpf":
        raise ValueError("Select a file inside an archive")
    if not folder.is_dir() or folder.resolve().is_relative_to(root.resolve()):
        raise ValueError("Choose an existing folder outside the game directory")
    path = safe_path(row.path)
    target = folder / Path(path).name
    if target.exists() or target.is_reserved():
        raise ValueError("Output already exists or has a reserved name")
    with tempfile.TemporaryFile(dir=folder) as temp:
        command(tool, "cat", str(root / safe_path(location) / path), output=temp)
        temp.seek(0)
        save(temp, target, row.size)
    return target



def family(selected, names):
    stem = re.sub(r"(?i)(?:_hi|_mid)?\.zft$", "", safe_path(selected))
    available = {name.casefold(): name for name in names}
    return [(label, available[key]) for label, suffix in
            (("High", "_hi.zft"), ("Mid", "_mid.zft"), ("Base", ".zft"))
            if (key := stem.casefold() + suffix) in available]


def model_sources(root, tool, location, selected, entries):
    variants = family(selected, (e.path for e in entries))
    if not variants:
        raise ValueError("Selected fragment is missing from the archive")
    stem = re.sub(r"(?i)(_hi|_mid)$", "", Path(selected).stem)
    sources = [(label, safe_path(location + "/" + name)) for label, name in variants]
    if "/vehicles/" in location.lower() and len(variants) >= 2:
        batch = stem + "_batchlod.zdr"
        matches = [e.path for e in find_all(root, tool, batch)
                   if Path(e.path).name.casefold() == batch.casefold()
                   and "/am_veh_batchlod.rpf/" in e.path.lower()]
        if len(matches) == 1:
            sources.append(("Batch", matches[0]))
    return stem, sources


def convert_lods(root, tool, sources, folder):
    files = []
    enhanced = tool.with_name("btvi-model" + tool.suffix)
    converter = enhanced if enhanced.is_file() else tool
    for label, path in sources:
        target = folder / label
        target.mkdir()
        command(converter, "convert", str(root / safe_path(path)), "-o", str(target))
        models = list(target.rglob("*.glb"))
        if len(models) != 1:
            raise ValueError(f"{label}: expected one converted GLB, got {len(models)}")
        files.append((label, path, models[0]))
        helper = enhanced if enhanced.is_file() else tool.with_name("btvi-lod" + tool.suffix)
        if label == "Mid" and "/vehicles_cars_" in path.lower() and helper.is_file():
            low = folder / "Low"
            low.mkdir()
            output = command(helper, "convert", str(root / safe_path(path)), "-o", str(low),
                             optional_slot=True)
            if output is None:
                continue
            extras = list(low.rglob("*.glb"))
            if len(extras) != 1:
                raise ValueError("Low: expected one GLB from the second model list")
            files.append(("Low", path, extras[0]))
    return files

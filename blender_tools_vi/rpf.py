"""RPF9 browser, selection and safe extraction."""
from dataclasses import dataclass
from pathlib import Path
import io
import re
import shutil

from . import archive, vocabulary

safe_path = archive.normalize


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



def scan(root, source, cache):
    rows = listing(root, "")
    lib = archive.library(root)
    lib.browsed.clear()
    lib.vocabulary = {}
    if source is None:
        return rows, ""
    try:
        if cache and (cache.resolve().is_relative_to(lib.root) or cache.resolve() == source.resolve()):
            cache = None
        index = vocabulary.load(source, cache)
    except (OSError, ValueError):
        return rows, "Vocabulary unavailable. Using built-in names."
    lib.vocabulary = index
    return rows, f"{len(index):,} names · {index.status}"


def listing(root, location):
    if not location:
        return [Entry(p.relative_to(root).as_posix(), p.stat().st_size, "rpf")
                for p in discover(root) if p.suffix.lower() == ".rpf"]
    lib = archive.library(root)
    if "vehicles_cars_" in location:
        lib.vehicles()
    rows = [Entry(lib.label(e), e.size, e.kind, f"{e.key:016x}") for e in lib.entries(location)]
    if ".rpf/" in location:
        lib.browsed.add(location)
    return rows


def find_all(root, term):
    term = term.lower().strip()
    if len(term) < 3 or not term.isprintable():
        raise ValueError("Enter a name, extension or hash of at least three characters")
    lib = archive.library(root)
    lib.vehicles()
    stem = term.rsplit(".",1)[0].split("/")[-1]
    if re.fullmatch(r"[a-z0-9_]+", stem):
        lib.add_car(re.sub(r"(_hi|_mid|_batchlod)$","",stem))
    rows = []
    # A vocabulary can name thousands of containers. Keep automatic descent limited to
    # built-in archives and locations the user has opened since the last scan.
    for file in discover(root):
        top = file.relative_to(root).as_posix()
        nested = [top + "/" + lib.label(r) for r in lib.entries(top)
                  if r.kind == "rpf" and r.key in lib.names]
        nested.extend(sorted(loc for loc in lib.browsed if loc.startswith(top + "/")))
        for loc in dict.fromkeys([top] + nested):
            for rec in lib.entries(loc):
                name = lib.label(rec)
                digest = f"{rec.key:016x}"
                if term in name.lower() or term in digest:
                    rows.append(Entry(loc+"/"+name,rec.size,rec.kind,digest))
                    if len(rows)>20000:
                        raise ValueError("Too many results. Enter a more specific name")
    return rows


def extract(root, location, row, folder):
    if not location or row.kind == "rpf":
        raise ValueError("Select an archive entry")
    if not folder.is_dir() or folder.resolve().is_relative_to(root.resolve()):
        raise ValueError("Choose a destination outside the game folder")
    target = folder / Path(safe_path(row.path)).name
    if target.exists() or target.is_reserved():
        raise ValueError("Output already exists or is reserved")
    data,_ = archive.library(root).read(location,int(row.digest,16),row.kind)
    save(io.BytesIO(data),target,row.size)
    return target


def family(selected, names):
    stem = re.sub(r"(?i)(?:_hi|_mid)?\.zft$", "", safe_path(selected))
    available = {name.casefold(): name for name in names}
    return [(label, available[key]) for label, suffix in
            (("High", "_hi.zft"), ("Mid", "_mid.zft"), ("Base", ".zft"))
            if (key := stem.casefold() + suffix) in available]

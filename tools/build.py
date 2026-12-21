"""Build and smoke-test Blender Tools VI without changing Blender preferences."""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tomllib
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "blender_tools_vi"
STEAM = r"C:\Program Files (x86)\Steam\steamapps\common\Blender\blender.exe"
MAX_VOCABULARY_BYTES = 128 * 1024 * 1024
OPENRAGE_SHA256 = "45f6423bc93112212a6f5457875d2ae6d5fcc6bb1a81f1b3076251eef2687116"
NOTICE = """Private build for local use. The vocabulary was supplied separately
and is not covered by the add-on licence.

OpenRage vocabulary credits include SparkIV (reditec and contributors),
GTA6_NameLists by Midget and GTA6-StringsDatabase by the OpenVI-CE team.
https://github.com/ragetools/openrage/blob/main/LICENSE-third-party.md
"""


def vocabulary_notice(data):
    if hashlib.sha256(data).hexdigest() == OPENRAGE_SHA256:
        return Path(__file__).with_name("openrage-vocabulary-notice.txt").read_text(encoding="utf-8")
    return NOTICE


def read_vocabulary(path):
    with path.open("rb") as stream:
        data = stream.read(MAX_VOCABULARY_BYTES + 1)
    if len(data) > MAX_VOCABULARY_BYTES:
        raise ValueError("Vocabulary exceeds 128 MiB")
    if not data.decode("utf-8-sig").strip():
        raise ValueError("Vocabulary is empty")
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vocabulary", type=Path, metavar="FILE",
                        help="Bundle a local vocabulary.txt with its matching notice")
    args = parser.parse_args(argv)
    try:
        vocabulary = read_vocabulary(args.vocabulary) if args.vocabulary else None
    except (OSError, ValueError) as error:
        parser.error(f"--vocabulary: {error}")
    blender = os.getenv("BLENDER_EXE") or shutil.which("blender") or STEAM
    if not Path(blender).is_file():
        raise SystemExit("Set BLENDER_EXE to the Blender executable path.")
    with (SOURCE / "blender_manifest.toml").open("rb") as file:
        manifest = tomllib.load(file)
    suffix = "-with-names" if vocabulary else ""
    archive = ROOT / "dist" / f"{manifest['id']}-{manifest['version']}{suffix}.zip"
    archive.parent.mkdir(exist_ok=True)
    for source in SOURCE.rglob("*.py"):
        compile(source.read_text(encoding="utf-8"), str(source), "exec")
    base = [blender, "--background", "--factory-startup"]
    subprocess.run(base + [
        "--command", "extension", "build", "--source-dir", SOURCE,
        "--output-filepath", archive,
    ], check=True)
    if vocabulary:
        with ZipFile(archive, "a", compression=ZIP_DEFLATED) as package:
            package.writestr("vocabulary.txt", vocabulary)
            package.writestr("vocabulary-notice.txt", vocabulary_notice(vocabulary))
    subprocess.run(base + [
        "--python-exit-code", "1", "--python", ROOT / "tests" / "smoke.py",
        "--", archive,
    ], check=True)


if __name__ == "__main__":
    main()

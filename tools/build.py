"""Build and smoke-test Blender Tools VI without changing Blender preferences."""

import os
from pathlib import Path
import shutil
import subprocess
import tomllib


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "blender_tools_vi"
STEAM = r"C:\Program Files (x86)\Steam\steamapps\common\Blender\blender.exe"


def main():
    blender = os.getenv("BLENDER_EXE") or shutil.which("blender") or STEAM
    if not Path(blender).is_file():
        raise SystemExit("Set BLENDER_EXE to the Blender executable path.")
    with (SOURCE / "blender_manifest.toml").open("rb") as file:
        manifest = tomllib.load(file)
    archive = ROOT / "dist" / f"{manifest['id']}-{manifest['version']}.zip"
    archive.parent.mkdir(exist_ok=True)
    for source in SOURCE.rglob("*.py"):
        compile(source.read_text(encoding="utf-8"), str(source), "exec")
    base = [blender, "--background", "--factory-startup"]
    subprocess.run(base + [
        "--command", "extension", "build", "--source-dir", SOURCE,
        "--output-filepath", archive,
    ], check=True)
    subprocess.run(base + [
        "--python-exit-code", "1", "--python", ROOT / "tests" / "smoke.py",
        "--", archive,
    ], check=True)


if __name__ == "__main__":
    main()

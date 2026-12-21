"""Verify that the current release actually serves the downloads advertised in both READMEs."""
import json
from pathlib import Path
import re
import sys
import tomllib


ROOT = Path(__file__).resolve().parents[1]


def check(release):
    with (ROOT / "blender_tools_vi/blender_manifest.toml").open("rb") as stream:
        version = tomllib.load(stream)["version"]
    tag = f"v{version}"
    if release["tagName"] != tag or release["isDraft"]:
        raise ValueError(f"Expected a published {tag}")
    base = f"https://github.com/Nazzgy/Blender-Tools-VI/releases/download/{tag}/"
    published = {a["name"] for a in release["assets"] if a["state"] == "uploaded" and a["size"] > 0}
    sample = {"Raptor.blend", "Raptor-Police-Blender-Sample.zip"}
    extension = {f"blender_tools_vi-{version}{suffix}.zip" for suffix in ("", "-with-names")}
    for path, required in (("README.md", extension | sample), ("samples/raptor/README.md", sample)):
        text = (ROOT / path).read_text(encoding="utf-8")
        links = set(re.findall(re.escape(base) + r"([\w.-]+)\)", text))
        if required - links:
            raise ValueError(f"{path} lacks download links for {sorted(required - links)}")
        if links - published:
            raise ValueError(f"{tag} lacks attachments linked from {path}: {sorted(links - published)}")
    print(f"Verified the extension and Raptor downloads for {tag}.")


if __name__ == "__main__":
    check(json.loads(sys.stdin.buffer.read().decode("utf-8-sig")))

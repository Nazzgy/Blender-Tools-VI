"""Load an external pack in Python and compare it with title-side file requests."""
from collections import Counter
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from blender_tools_vi import archive


def requests(lines):
    paths = Counter()
    for line in lines:
        match = re.search(r'larp_hle::modules::files: title path: passed to the host path=G:[\\/](.+?\.rpf) host=', line, re.I)
        if match:
            paths[match[1].replace("\\", "/").lower()] += 1
    return paths


def load_pack(root, name):
    lib = archive.library(root)
    loc = f"pack/{name}/{name}.rpf"
    if not re.fullmatch("[a-z0-9_]+", name):
        raise ValueError("Invalid pack name")

    def xml(path):
        return ET.fromstring(lib.read(loc, path, "")[0])

    setup = xml("setup2.xml")
    content = xml(setup.findtext("datFile"))
    if setup.tag != "SSetupData" or content.tag != "CDataFileMgr__ContentDef":
        raise ValueError("Unknown pack layout")
    changes = []
    for item in content.findall("includedChangesets/Item/loadPath"):
        path = item.text.removeprefix("$(root)/")
        changes.append(xml(path).findtext("id"))
    return dict(path=loc, entries=len(lib.entries(loc)), device=setup.findtext("deviceName"),
                changes=changes)


def audit(root, log, name):
    pack = load_pack(root, name)
    with log.open(encoding="utf-8", errors="replace") as stream:
        calls = requests(stream)
    if not calls["appdata0.rpf"] or not calls["common.rpf"]:
        raise ValueError("Missing startup trace controls")
    return dict(python_pack=pack, title_requests=dict(calls),
                candidate_requests=calls[pack["path"]], engine_mount="unverified")


if __name__ == "__main__":
    print(json.dumps(audit(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]), indent=2))

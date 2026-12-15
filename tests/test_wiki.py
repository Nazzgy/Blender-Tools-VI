"""Check wiki navigation and, when provided, the source of measured examples."""
import json
import os
from collections import Counter
from pathlib import Path
import re
import unittest

from tools.fragment_physics import hull_line

ROOT = Path(__file__).resolve().parents[1]
WIKI = ROOT / "docs/wiki"
REPORT = os.getenv("BTVI_PHYSICS_REPORT")


class WikiTests(unittest.TestCase):
    def test_links_and_index(self):
        home = WIKI / "Home.md"
        pages = list(WIKI.glob("*.md"))
        self.assertIn("docs/wiki/Home.md", (ROOT / "README.md").read_text(encoding="utf-8"))
        for page in pages:
            if page != home:
                self.assertIn("(" + page.name + ")", home.read_text(encoding="utf-8"))
            for link in re.findall(r"\]\(([^)]+)\)", page.read_text(encoding="utf-8")):
                if not link.startswith(("https://", "#")):
                    dest = (page.parent / link.split("#")[0]).resolve()
                    self.assertTrue(dest.is_relative_to(ROOT) and dest.is_file(), link)

    @unittest.skipUnless(REPORT, "Set BTVI_PHYSICS_REPORT to the full local audit")
    def test_examples_from_full_audit(self):
        data = json.loads(Path(REPORT).read_text(encoding="utf-8"))
        self.assertEqual(len(data["cars"]), 143)
        self.assertEqual(data["summary"]["observations"], {})
        self.assertEqual(data["summary"]["validated_hulls"], 143)
        self.assertEqual(data["summary"]["smaller_lower_median"], 142)
        hull = (WIKI / "Hull-grids.md").read_text(encoding="utf-8")
        for model in ("Picador", "Banshee", "Baller2", "Wastelander"):
            self.assertIn(hull_line(model, data["hulls"][model.lower()]), hull)
        for name in ("Picador", "Banshee", "Baller2", "Sultan", "Bandito"):
            values = [data["cars"][name.lower()][k]["mass"] for k in ("_hi","_mid","base")]
            line = f"| {name} | " + " | ".join(f"{n:.3f}" for n in values) + " |"
            self.assertIn(line, (WIKI / "Joints-and-damage.md").read_text(encoding="utf-8"))
        records = Counter()
        for car in data["cars"].values():
            for child in car["_hi"]["children"]:
                records.update(set(child.get("bound", {}).get("material_records", [])))
        self.assertEqual(len(records), 48)
        page = (WIKI / "Fragment-physics.md").read_text(encoding="utf-8")
        for key in ("5630000000000000", "416f000000000000", "4f36008400000000", "cc5d008400000000"):
            prefix = int.from_bytes(bytes.fromhex(key[:4]), "little")
            self.assertIn(f"| `{key}` | `{prefix:04X}` | {records[key]:,} |", page)

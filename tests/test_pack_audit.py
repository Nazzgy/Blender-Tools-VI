"""Keep physical mounts separate from virtual device overlays."""
import json
import os
from pathlib import Path
import unittest

from tools.pack_audit import resolve_paths
from tools.mount_trial import trial
from blender_tools_vi import archive


class MountTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("BTVI_TEST_GAME"), "Set BTVI_TEST_GAME to local test data")
    def test_in_memory_mount(self):
        result = trial(archive.library(Path(os.environ["BTVI_TEST_GAME"])))
        self.assertEqual(result["device_entries"], [50, 52])
        self.assertEqual(result["group_entries"], [22, 24])
        self.assertEqual(result["candidate"], ("btvi:/", "pack/btvi/btvi.rpf"))
        self.assertFalse(result["installed"] or result["runtime_tested"])

    def test_device_can_mount_two_archives(self):
        folders = [("a_GC:/", "%ROOT%/pack/a/"), ("a:/", "a_GC:/data/")]
        rows = [("a:/", "a_GC:/main.rpf"), ("a:/", "a_GC:/script.rpf"), ("core:/", "common.rpf")]
        self.assertEqual(list(resolve_paths(folders, rows)), [
            ("a:/", "pack/a/main.rpf"), ("a:/", "pack/a/script.rpf"), ("core:/", "common.rpf")])

    def test_no_guessing_unknown_device(self):
        with self.assertRaises(KeyError):
            list(resolve_paths([], [("a:/", "missing:/a.rpf")]))

    @unittest.skipUnless(os.getenv("BTVI_PACK_REPORT"), "Set BTVI_PACK_REPORT to the measured pack audit")
    def test_wiki_measurements(self):
        report = json.loads(Path(os.environ["BTVI_PACK_REPORT"]).read_text(encoding="utf-8-sig"))
        self.assertEqual(report["unlisted"], ["appdata0.rpf"])
        self.assertEqual(report["mandatory_packs"], 0)
        self.assertEqual(report["missing"] + report["unresolved"], [])
        self.assertEqual(len(report["declarations"]), 21)
        self.assertEqual(report["vehicle_archives"], 52)
        packs = report["packs"]
        self.assertEqual(len(packs), 10)
        self.assertEqual(sum(bool(p["setup"]) for p in packs.values()), 9)
        for key, expected in (("directories", 1823), ("zft", 63), ("stock_zft", 0), ("vehicle_metadata", 0)):
            self.assertEqual(sum(p["counts"].get(key, 0) for p in packs.values()), expected)
        bvh = packs["pack/core_bvh4/core_bvh4.rpf"]
        for stem in ("picador", "picador_mid", "picador_hi"):
            self.assertEqual(bvh["counts"][stem + ".zbft"], 1)
        self.assertEqual(bvh["fragment_sources"]["levels/americas/vehicles/vehicles_cars_pickup_bvh"], 3)

"""An offline identity experiment preserves both donor and body data."""
import json
import os
from pathlib import Path
import tempfile
import tomllib
import unittest
from zipfile import ZipFile

from blender_tools_vi import stock_clone


class CloneTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("BTVI_TEST_GAME"), "Set BTVI_TEST_GAME for local registry tests")
    def test_separate_pickup_registry(self):
        lib = stock_clone.archive.library(Path(os.environ["BTVI_TEST_GAME"]))
        loc = "levels.rpf/" + stock_clone.archive.CARS + "pickup.rpf"
        original = stock_clone.Registry(lib.read(loc, "vehicles_cars_pickup", "zmt")[0])
        before = original.body("picador")
        payload, report = original.with_vehicle("picador", "btvipic")
        after = stock_clone.Registry(payload)
        self.assertEqual(original.body("picador"), before)
        self.assertEqual(after.body("picador"), after.body("btvipic"))
        self.assertEqual(after.body("btvipic"), (before[0], before[1] + 2))
        self.assertFalse(report["registered_in_game"])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            after.with_vehicle("picador", "btvipic")

    def test_blender_permission_length(self):
        manifest = Path(stock_clone.__file__).with_name("blender_manifest.toml")
        for description in tomllib.loads(manifest.read_text(encoding="utf-8"))["permissions"].values():
            self.assertLessEqual(len(description), 64)

    def test_name_is_a_new_local_stem(self):
        for value in ("picador", "PICADOR", "../x", "bad/name", "car_hi", "car_mid", "abc.zft", "", "con"):
            with self.assertRaises(ValueError):
                stock_clone.validate_name(value, {"picador"})
        self.assertEqual(stock_clone.validate_name("btvipic", {"picador"}), "btvipic")

    def test_manifest_and_payload_identity(self):
        entries = {"donor" + suffix: (17, b"example fragment") for suffix in stock_clone.SUFFIXES}
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "trial.o6veh"
            stock_clone.write_pack(dest, "cars_sedan", "donor", "trial", entries)
            with ZipFile(dest) as z:
                m = json.loads(z.read("manifest.json"))
                self.assertEqual((m["donor"], m["name"], m["ownWheels"]), ("donor", "trial", False))
                self.assertEqual(len(m["entries"]), 3)
                for e in m["entries"]:
                    self.assertEqual(e["kind"], 3)
                    self.assertEqual(e["flags"], 17)
                    self.assertEqual(z.read(e["file"]), entries[e["entry"]][1])
            with self.assertRaises(FileExistsError):
                stock_clone.write_pack(dest, "cars_sedan", "donor", "trial", entries)

    def test_reject_bad_psin(self):
        for data in (b"", b"PSIN\\0", b"PSIN" + bytes(8)):
            with self.assertRaises(ValueError):
                stock_clone.Registry(data)

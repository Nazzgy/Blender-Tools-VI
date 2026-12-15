"""Browse one RPF9 at a time. Never overwrite or keep a partial extraction."""
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_tools_vi"))
import rpf


class ArchiveTests(unittest.TestCase):
    def test_lod_family(self):
        names = ["car.zft", "car_hi.zft", "car_mid.zft", "car_bumper_hi.zft",
                 "other/car_hi.zft", "car2.zft"]
        for selected in names[:3]:
            assert rpf.family(selected, names) == [
                ("High", "car_hi.zft"), ("Mid", "car_mid.zft"), ("Base", "car.zft")]
        assert rpf.family("car_mid.zft", ["car_mid.zft"]) == [("Mid", "car_mid.zft")]

    def test_extra_slot_is_optional(self):
        def fake_convert(tool, action, source, flag, output, **kwargs):
            if kwargs.get("optional_slot") and missing:
                return None
            (Path(output) / "vehicle.glb").write_bytes(b"fixture")
            return b"ok"

        with tempfile.TemporaryDirectory() as tmp, patch.object(rpf, "command", fake_convert):
            root = Path(tmp)
            tool = root / "vicerpf.exe"
            sources = [("Mid", "levels.rpf/vehicles_cars_sport.rpf/car_mid.zft")]
            for index, missing in enumerate((False, True, False)):
                if index == 1:
                    (root / "btvi-lod.exe").touch()
                folder = root / str(index)
                folder.mkdir()
                result = rpf.convert_lods(root, tool, sources, folder)
                assert [file[0] for file in result] == (["Mid", "Low"] if index == 2 else ["Mid"])

    def test_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pack").mkdir()
            (root / "pack/a.rpf").write_bytes(b"9FPR" + bytes(60))
            (root / "bad.rpf").write_bytes(b"7FPR" + bytes(60))
            self.assertEqual(list(rpf.discover(root)), [root / "pack/a.rpf"])

    def test_paths(self):
        for name in ("../a", "foo/../../a", "C:/file", "/abs", "a\\..\\x", "a//b"):
            with self.assertRaises(ValueError):
                rpf.safe_path(name)
        self.assertEqual(rpf.safe_path("a.rpf/foo.zdr"), "a.rpf/foo.zdr")

    def test_nested_names(self):
        data = (b'{"path":"top.rpf/maps/a.rpf/city/block.zdr",'
                b'"size":100,"type":"zdr","hash":"abc"}')
        with patch.object(rpf, "command", return_value=data):
            rows = rpf.listing(Path("root"), "top.rpf/maps/a.rpf", Path("tool"))
        self.assertEqual(rows, [rpf.Entry("city/block.zdr", 100, "zdr", "abc")])

    def test_no_game_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            row = rpf.Entry("model.zdr", 4, "zdr")
            with self.assertRaisesRegex(ValueError, "outside"):
                rpf.extract(root, "a.rpf", row, root, Path("tool"))

    def test_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "x.zdr"
            with self.assertRaises(ValueError):
                rpf.save(io.BytesIO(b"a"), target, 4)
            self.assertFalse(target.exists())
            rpf.save(io.BytesIO(b"data"), target, 4)
            with self.assertRaises(FileExistsError):
                rpf.save(io.BytesIO(b"test"), target, 4)
            self.assertEqual(target.read_bytes(), b"data")

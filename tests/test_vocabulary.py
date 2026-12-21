"""A local vocabulary decorates RPF entries without changing their identity or scan scope."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from blender_tools_vi import archive, rpf, vocabulary


def record(name, kind):
    return archive.Record(archive.name64(name), kind, 0, 16, 11, 0, (), b"", False)


class NamesTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.root = base / "game"
        self.root.mkdir()
        self.source = base / "vocabulary.txt"
        self.source.write_bytes(b"\xef\xbb\xbf// title\r\n\r\nTest/Space name.meta\r\n"
                                b"model_hi\nMODEL_HI\nx+y@a[1]\n  last  ")
        self.cache = base / "user" / "names.bin"
        self.addCleanup(archive.library.cache_clear)

    def test_roundtrip_reuses_index_and_does_not_rehash(self):
        expected = ["test/space name.meta", "model_hi", "x+y@a[1]", "last"]
        keys = [archive.name64(name) for name in expected]
        original = self.source.read_bytes()
        index = vocabulary.load(self.source, self.cache)
        self.assertEqual(index.status, "cache built")
        self.assertEqual(len(index), len(expected))
        self.assertEqual([index.get(k) for k in keys], expected)
        self.assertIsNone(index.get(0))
        self.assertIsNone(index.get(2**64 - 1))
        with patch.object(archive, "name64", side_effect=AssertionError("warm hash")):
            warm = vocabulary.load(self.source, self.cache)
            self.assertEqual(warm.status, "cached")
            self.assertEqual([warm.get(k) for k in keys], expected)
        self.assertEqual(original, self.source.read_bytes())

    def test_changed_source_same_size_and_damaged_cache_are_rebuilt(self):
        self.source.write_bytes(b"first")
        vocabulary.load(self.source, self.cache)
        self.source.write_bytes(b"other")
        changed = vocabulary.load(self.source, self.cache)
        self.assertIsNone(changed.get(archive.name64("first")))
        self.assertEqual(changed.get(archive.name64("other")), "other")
        data = self.cache.read_bytes()
        for bad in (b"", data[:-1], data[:-1] + bytes([data[-1] ^ 1])):
            self.cache.write_bytes(bad)
            self.assertEqual(vocabulary.load(self.source, self.cache).status, "cache built")
            self.assertEqual(self.cache.read_bytes(), data)

    def test_unsafe_ambiguous_and_colliding_names_are_never_labels(self):
        self.source.write_text("../escape\n/absolute\nx:y\nbad\\..\\name\nx//y\n"
                               "folder.rpf/child\n0123456789ABCDEF\nnul\0x\nsafe\n")
        self.assertEqual(len(vocabulary.load(self.source, None)), 1)
        self.source.write_text("one\ntwo\none\nthree\n")
        with patch.object(archive, "name64", side_effect=lambda n: 1 if n != "three" else 2):
            names = vocabulary.load(self.source, None)
            self.assertIsNone(names.get(1))
            self.assertEqual(names.get(2), "three")

    def test_cache_write_denied_and_game_folder_stay_read_only(self):
        self.cache.parent.write_bytes(b"blocked")
        for path in (self.cache, self.root / "bad.bin", self.source):
            _, status = rpf.scan(self.root, self.source, path)
            self.assertIn("memory only", status)
            self.assertEqual(archive.library(self.root).label(record("model_hi", "zft")),
                             "model_hi.zft")
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertEqual(self.cache.parent.read_bytes(), b"blocked")
        self.assertTrue(self.source.read_bytes().startswith(b"\xef\xbb\xbf"))

    def test_listing_search_and_missing_source_fallback(self):
        lib = archive.library(self.root)
        (self.root / "top.rpf").write_bytes(b"9FPR" + bytes(60))
        self.source.write_text("packs/new\nx+y@a[1]\ntest/space name.meta\n")
        child = "top.rpf/packs/new.rpf"
        unknown = record("unknown", "zft")
        tables = {"top.rpf": [record("packs/new", "rpf"), record("test/space name.meta", "")],
                  child: [record("x+y@a[1]", "zdr"), unknown]}
        with patch.object(lib, "entries", side_effect=tables.__getitem__) as entries, \
                patch.object(lib, "vehicles", return_value=set()):
            rows, message = rpf.scan(self.root, self.source, self.cache)
            self.assertEqual(rows[0].path, "top.rpf")
            self.assertIn("3 names", message)
            self.assertEqual(rpf.find_all(self.root, "space name")[0].path,
                             "top.rpf/test/space name.meta")
            self.assertNotIn(child, [call.args[0] for call in entries.call_args_list])
            self.assertEqual(rpf.listing(self.root, "top.rpf")[0].path, "packs/new.rpf")
            named, fallback = rpf.listing(self.root, child)
            self.assertEqual(named.path, "x+y@a[1].zdr")
            self.assertEqual(fallback.path, f"{unknown.key:016x}.zft")
            for term in ("x+y@a[1]", named.digest):
                result, = rpf.find_all(self.root, term)
                self.assertEqual(result.path, child + "/" + named.path)
                self.assertEqual(result.digest, named.digest)
            self.source.unlink()
            _, status = rpf.scan(self.root, self.source, self.cache)
            self.assertIn("unavailable", status)
            self.assertEqual(rpf.listing(self.root, child)[0].path, named.digest + ".zdr")

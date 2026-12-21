"""Verify optional private ZIP data without launching Blender."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from tools import build


class BuildTests(unittest.TestCase):
    def test_release_notice_only_for_pinned_vocabulary(self):
        data = b"example\n"
        with patch.object(build, "OPENRAGE_SHA256", build.hashlib.sha256(data).hexdigest()):
            notice = build.vocabulary_notice(data)
            self.assertIn("MIT License", notice)
            self.assertIn("OpenRage contributors", notice)
            self.assertIn("SparkIV", notice)
            self.assertNotIn("Private build", notice)
            self.assertIn("Private build", build.vocabulary_notice(data + b"user\n"))

    def test_only_private_build_includes_verbatim_vocabulary_before_smoke(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "personal.txt"
            source.write_bytes(b"// example\r\nmodel_1\r\n")
            for private in (True, False):
                def simulate(command, *, check):
                    archive = command[-1]
                    self.assertTrue(check)
                    self.assertEqual(archive.name.endswith("-with-names.zip"), private)
                    if "--command" in command:
                        with ZipFile(archive, "w") as package:
                            package.writestr("__init__.py", "")
                        return
                    with ZipFile(archive) as package:
                        if private:
                            self.assertEqual(package.read("vocabulary.txt"), source.read_bytes())
                            notice = package.read("vocabulary-notice.txt")
                            self.assertIn(b"SparkIV", notice)
                            self.assertNotIn(source.name.encode(), notice)
                        else:
                            self.assertEqual(package.namelist(), ["__init__.py"])

                with patch.object(build, "ROOT", root), patch.dict(
                    build.os.environ, BLENDER_EXE=sys.executable
                ), patch.object(build.subprocess, "run", side_effect=simulate) as run:
                    build.main(["--vocabulary", str(source)] if private else [])
                    self.assertEqual(run.call_count, 2)

    def test_bad_vocabulary_stops_before_build(self):
        with TemporaryDirectory() as folder, patch.object(build.subprocess, "run") as run:
            path = Path(folder) / "words.txt"
            with patch.object(build, "MAX_VOCABULARY_BYTES", 4), patch("sys.stderr"):
                for data in (None, b"", b" \n", b"\xff", b"abcde"):
                    if data is not None:
                        path.write_bytes(data)
                    with self.assertRaises(SystemExit):
                        build.main(["--vocabulary", str(path)])
            run.assert_not_called()

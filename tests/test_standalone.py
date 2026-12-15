"""Production package runs with Blender's Python, without helper executables or caches."""
import ast
import sys
import unittest
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "blender_tools_vi"
sys.path.insert(0, str(PACKAGE))


class Standalone(unittest.TestCase):
    def test_python_only(self):
        for path in PACKAGE.rglob("*"):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            self.assertIn(path.suffix, (".py", ".toml"))
            if path.suffix == ".py":
                for node in ast.walk(ast.parse(path.read_text(encoding="utf8"))):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            self.assertNotIn(alias.name, ("subprocess", "ctypes", "sixng", "vicerpf"))
                    if isinstance(node, ast.ImportFrom):
                        self.assertNotIn(node.module, ("subprocess", "ctypes", "sixng", "vicerpf"))

    def test_hash(self):
        from archive import name64
        self.assertEqual(name64("Picador"), 0x0BF60E4074345147)
        self.assertEqual(name64("picador_mid"), 0x699892DC9A368617)

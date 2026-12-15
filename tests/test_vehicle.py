"""The selected part set supplies the endpoints, not the texture alone."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_tools_vi"))
import vehicle


class VehicleTests(unittest.TestCase):
    def test_ranges(self):
        part = dict(metal=[0.1, 0.8], rough=[0.2, 0.6], coat=12)
        coat = dict(use_clear_coat=True, clear_coat_intensity=0.75, clear_coat_roughness=0.09)
        low, high, finish = vehicle.parameters(part, {"0000000c": coat})
        self.assertEqual(low, (0.1, 0.2, 0))
        self.assertEqual(high, (0.8, 0.6, 0))
        self.assertEqual(finish, (0.75, 0.09, 0))

    def test_invalid_name(self):
        for name in ("..", "a/b", "-o", "C:/foo", ""):
            with self.assertRaises(ValueError):
                vehicle.convert(None, None, None, name, 0, None)

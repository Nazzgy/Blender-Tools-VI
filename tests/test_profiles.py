"""The car's profile controls High/Mid/Low/Base. Batch is always manual."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_tools_vi"))
import profiles


class Profiles(unittest.TestCase):
    def test_hash_and_config(self):
        self.assertEqual(profiles.joaat("lod_dist_car_small"), 0x030CDE2C)

    def test_boundaries(self):
        for d, name in [(0,"High"), (7.99,"High"), (8,"Mid"), (24.99,"Mid"),
                        (25,"Low"), (64.99,"Low"), (65,"Base"), (10000,"Base")]:
            self.assertEqual(profiles.choose(d, (8,25,65)), name)

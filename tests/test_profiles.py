"""The car's profile controls High/Mid/Low/Base. Batch is always manual."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender_tools_vi"))
import profiles


def fixture(values=(10, 30, 75, -1)):
    groups = "".join("<Item><_0xCF2C3446>" + "".join(f"<Item>{x}</Item>" for x in group)
                     + "</_0xCF2C3446></Item>" for group in (values[:1], values[1:3], values[3:]))
    return (f"<root><Item><name>0x7413FE72</name><_0x7C95B21E>{groups}</_0x7C95B21E>"
            "<_0x36973794><Item>8</Item></_0x36973794></Item></root>")


class Profiles(unittest.TestCase):
    def test_hash_and_config(self):
        self.assertEqual(profiles.joaat("lod_dist_car_small"), 0x030CDE2C)
        xml = "<root><_0xAE0171D0>lod_dist_car_large</_0xAE0171D0></root>"
        self.assertEqual(profiles.parse(xml, fixture()), ("lod_dist_car_large", (10, 30, 75)))
        with self.assertRaises(ValueError):
            profiles.parse(xml, fixture((12, 12, 60, -1)))
        with self.assertRaises(ValueError):
            profiles.parse(xml, fixture((8, 25, 65, 99)))
        with self.assertRaises(ValueError):
            profiles.parse("<root/>", fixture())

    def test_boundaries(self):
        for d, name in [(0,"High"), (7.99,"High"), (8,"Mid"), (24.99,"Mid"),
                        (25,"Low"), (64.99,"Low"), (65,"Base"), (10000,"Base")]:
            self.assertEqual(profiles.choose(d, (8,25,65)), name)

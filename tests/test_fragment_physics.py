"""Synthetic fixtures for geometric and bookkeeping checks. No game assets."""
import struct
import unittest
from types import SimpleNamespace

from tools.fragment_physics import half_open, hull_grid, limits, summarize


class Fixture:
    def __init__(self):
        self.data = bytearray(512)

    def u(self, pos, fmt="I"):
        return struct.unpack_from("<"+fmt, self.data, pos)[0]

    def ptr(self, pos):
        return self.u(pos, "Q") - 0x50000000

    end = 512


class FragmentTests(unittest.TestCase):
    def test_child_ranges_are_half_open(self):
        self.assertEqual(list(half_open(2, 4, 4)), [2, 3])
        self.assertFalse(half_open(4, 4, 4))
        for lo, hi in ((2, 1), (-1, 3), (0, 5)):
            with self.assertRaises(ValueError):
                half_open(lo, hi, 4)

    def test_joint_names_come_from_hash_and_unknowns_are_retained(self):
        m = Fixture()
        struct.pack_into("<Q", m.data, 144, 0x50000000 + 176)
        struct.pack_into("<H6xQ", m.data, 216, 1, 0x50000000 + 256)
        struct.pack_into("<3f4x3f4xI", m.data, 256, 0, 0, -1.25, 0, 0, 0, 23)
        self.assertIsNone(limits(m, 0, {})["rotation"][0]["name"])
        row = limits(m, 0, {23:"door"})["rotation"][0]
        self.assertEqual((row["name"], row["low"][2]), ("door", -1.25))
        struct.pack_into("<H", m.data, 216, 6)
        with self.assertRaises(ValueError):
            limits(m, 0, {})

    def test_empty_and_reordered_cells(self):
        buf = bytearray(200)
        struct.pack_into("<ffIIfff", buf, 0, 0.5, 0, 2, 2, -1, 3, 0)
        struct.pack_into("<4i", buf, 32, -1, 1, 0, -1)
        struct.pack_into("<3f", buf, 64, -1, 3.5, 0)
        struct.pack_into("<3f", buf, 88, -0.5, 3, 1)
        struct.pack_into("<3f", buf, 144, 0, 0, -1)
        rows = {0xA8AA3845:[0], 0xC33A3557:[64,88], 0x504D1013:[128]}
        db = SimpleNamespace(data=buf, regions=[(20,16,32)],
                             rows=lambda k: ((p,{}) for p in rows[k]))
        result = hull_grid(db)
        self.assertEqual((result["occupied"],result["max_xy_error"],result["nonunit_vectors"]), (2,0,0))
        struct.pack_into("<i", buf, 36, 0)
        with self.assertRaises(ValueError):
            hull_grid(db)

    def test_mass_can_change_without_geometry_change(self):
        def variant(mass):
            return dict(groups=[], children=[dict(bound={"kind":3}, index=0, mass=mass)],
                        mass=mass, sum_mass=mass, inverse_mass=1/mass, centroid=[0,0,0],
                        joints={"rotation":[],"translation":[]}, observations={})
        car = {"_hi":variant(10), "_mid":variant(10), "base":variant(5)}
        result = summarize({"sample":car})
        self.assertEqual(result["same_shape_and_origin"],1)
        self.assertEqual(result["same_mass"],0)
        self.assertEqual(result["differing_base"],["sample"])
        self.assertEqual(result["mass_matches"],3)

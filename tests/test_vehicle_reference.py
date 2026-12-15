"""Small artificial records exercise report logic without opening the game."""
import struct
import unittest
from tools.vehicle_reference import donor_row, priority_list, profiles, summary


class ReferenceTests(unittest.TestCase):
    def test_axle_centres_use_both_sides(self):
        coords = dict(lf=(-1, 2, 0), rf=(1, 1, 0), lr=(-0.7, -1, 0), rr=(0.8, -1, 0))
        bones = [dict(name="wheel_" + k, pivot=v) for k,v in coords.items()]
        row = donor_row(dict(name="car", path="vehicles_cars_sedan.rpf",
                             rigs={"car_hi.zft": bones}, physics_groups={"car_hi.zft": []},
                             refs={"recipes_32": 1},
                             levels={"car_hi.zft/0/0": dict(dimensions=(2,4,1), triangles=12)}))
        self.assertEqual((row["wheelbase"], row["front_track"], row["rear_track"]), (2.5, 2, 1.5))

    def test_priority_names_preserve_duplicates_and_ignore_trailing_sections(self):
        blob = bytearray(80)
        struct.pack_into(">4sI", blob, 0, b"PSIN", 64)
        struct.pack_into("<II", blob, 8, 0x4A, 12)
        struct.pack_into("<I4xIIQ", blob, 24, profiles.joaat("priority_1"), 3, 3, 1)
        struct.pack_into("<III", blob, 48, 1, 2, 1)
        self.assertEqual(priority_list(blob), (1, 2, 1))
        struct.pack_into("<I", blob, 32, 4)
        with self.assertRaises(ValueError):
            priority_list(blob)

    def test_compare_pivots_separately_from_tags(self):
        bones = [dict(name="root", parent=-1, tag=1, pivot=(0, 0, 0)),
                 dict(name="door", parent=0, tag=1, pivot=(1, 0, 0))]
        sample = dict(name="sample", rigs={name: [b.copy() for b in bones]
                      for name in ("sample_hi.zft", "sample_mid.zft", "sample.zft")},
                      physics_groups={"sample_hi.zft": ["root"]}, refs={},
                      levels={"sample_hi.zft/0/0": {"triangles": 1, "chunks": []}})
        sample["rigs"]["sample_mid.zft"][1]["pivot"] = (2, 0, 0)
        result = summary([sample])
        self.assertEqual(result["same_pivots"], 0)
        self.assertEqual(result["same_names_parents_tags"], 1)
        self.assertEqual(result["duplicate_tags"], 1)

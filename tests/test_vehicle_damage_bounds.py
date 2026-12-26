"""Synthetic single-cage damage bounds, independent of any installed assets."""

import struct
import unittest

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "Use Blender's Python")
class DamageBounds(unittest.TestCase):
    def setUp(self):
        from blender_tools_vi import vehicle_damage_bounds as db
        from blender_tools_vi.geometry import Resource
        from blender_tools_vi.vehicle_rig import Chassis, Collider, Joint

        self.db = db
        self.resource = Resource
        origin = np.eye(4)
        door = np.eye(4)
        door[0, 3] = 2
        shell = np.eye(4)
        shell[:2, :2] = [[0, -1], [1, 0]]
        shell[1, 3] = 2
        cap = shell.copy()
        cap[0, 3] = 1
        self.rig = Chassis(
            [
                Joint("chassis", -1, origin),
                Joint("door", 0, door),
                Joint("bodyshell", 0, shell),
                Joint("wheel_lf", 0, origin),
            ],
            [
                Collider("frame", "chassis", 3, origin, (0.5, 0.5, 0.5), 50),
                Collider("door", "door", 3, door, (0.3, 0.25, 0.6), 8),
                Collider("cap", "bodyshell", 3, cap, (0.25, 1.5, 0.2), 1),
                Collider("wheel", "wheel_lf", 8, origin, (1, 2, 2), 10),
            ],
        )
        self.nodes = np.array(
            [(x, y, z) for y in (-3, 0, 3) for x in (3, 0, -3) for z in (-3, 0, 3)], dtype="<f4"
        )
        self.cells = np.array(
            [[base + d for d in (0, 1, 3, 4, 9, 10, 12, 13)] for base in (0, 1, 3, 4, 9, 10, 12, 13)],
            dtype="<u2",
        )
        self.q = 16
        self.v = bytearray(384)
        self.v[self.q + 0xF0] = 72
        self.args = (self.q, self.nodes, self.cells, self.rig)
        db.write(self.v, *self.args)
        self.r = Resource(self.v, len(self.v))

    def test_group_ranges_and_local_box(self):
        r, q = self.r, self.q
        self.db.verify(r, *self.args)
        self.assertEqual(self.v[q + 0xF0], 72)
        self.assertEqual(self.v[q + 0xA0 : q + 0xC0], bytes(32))
        groups = r.array(r.ptr(q + 0x80), "H", 12).reshape(2, 6)
        self.assertEqual(groups.tolist(), [[3, 0, 0, 0, 1, 0], [3, 2, 2, 0, 1, 1]])
        self.assertEqual(r.array(r.ptr(q + 0xC0), "H", 4).tolist(), [0, 65535, 1, 65535])
        box = r.ptr(q + 0x90) + 48
        np.testing.assert_allclose(r.array(box, "f", 3), [0, -1, 0])
        self.assertEqual(r.array(box + 12, "H", 2).tolist(), [2, 1])
        np.testing.assert_allclose(r.array(box + 16, "f", 7), [0, 0, 0, 1, 0.25, 1.5, 0.2])
        self.assertEqual(r.u(box + 44), 6)
        self.assertEqual(self.v[r.ptr(q + 0x128) : r.ptr(q + 0x128) + 120], bytes(120))

    def test_union_samples_are_continuous_across_all_three_axes(self):
        r, q = self.r, self.q
        base = r.ptr(q + 0xE0)
        self.assertEqual(r.array(r.ptr(q + 0x50), "H", 8).tolist(), list(range(8)))
        sdf = np.stack([r.array(r.ptr(base + i * 112 + 88), "f", 64) for i in range(8)]).reshape(
            2, 2, 2, 4, 4, 4
        )
        for axis in range(3):
            low, high = (sdf.take(i, axis=axis) for i in (0, 1))
            np.testing.assert_array_equal(low.take(-1, axis=axis + 2), high.take(0, axis=axis + 2))
        field = sdf[1, 0, 1]
        self.assertAlmostEqual(field[0, 3, 0], -0.5)  # frame centre
        self.assertAlmostEqual(field[0, 1, 0], -0.25)  # moving door included in field
        self.assertAlmostEqual(field[2, 3, 0], -0.2)  # oriented cap
        self.assertAlmostEqual(field[1, 3, 0], 0.5)  # disc ignored
        self.assertAlmostEqual(field[0, 3, 3], 2.5)

    def test_detect_corruption(self):
        p, q = self.r.ptr, self.q
        field = p(q + 0xE0)
        for pos in (
            p(q + 0x50),
            p(q + 0x80),
            p(q + 0x90) + 44,
            p(q + 0xC0),
            q + 0xA0,
            q + 0xB0,
            field + 68,
            field + 96,
            p(field + 88) + 4,
            p(q + 0x128),
            q + 0x128 + 8,
        ):
            with self.subTest(offset=pos):
                bad = self.v.copy()
                bad[pos] ^= 1
                with self.assertRaises(ValueError):
                    self.db.verify(self.resource(bad, len(bad)), *self.args)
        bad = self.v.copy()
        struct.pack_into("<Q", bad, field + 112 + 88, self.r.u(field + 88, "Q"))
        with self.assertRaises(ValueError):
            self.db.verify(self.resource(bad, len(bad)), *self.args)

    def test_reject_occupied_table_and_bad_topology(self):
        with self.assertRaises(ValueError):
            self.db.write(self.v, *self.args)
        self.cells[0, 0] = 65535
        with self.assertRaises(ValueError):
            self.db.write(bytearray(384), *self.args)

    def test_multiple_boxes_per_group_and_disc_only_rejection(self):
        from blender_tools_vi.vehicle_rig import Chassis, Collider

        extra = Collider("roof", "chassis", 3, np.eye(4), (1, 1, 0.2), 3)
        rig = Chassis(self.rig.joints, [*self.rig.shapes, extra])
        args = (self.q, self.nodes, self.cells, rig)
        v = bytearray(384)
        self.db.write(v, *args)
        r = self.resource(v, len(v))
        self.db.verify(r, *args)
        self.assertEqual(
            r.array(r.ptr(self.q + 0x80), "H", 12).tolist(), [3, 0, 0, 0, 2, 0, 3, 2, 2, 0, 1, 2]
        )
        self.assertEqual(r.array(r.ptr(self.q + 0xC0), "H", 5).tolist(), [0, 1, 65535, 2, 65535])
        disc = Collider("test_disc", "chassis", 8, np.eye(4), (1, 1, 1), 1)
        with self.assertRaisesRegex(ValueError, "box"):
            self.db.write(bytearray(384), self.q, self.nodes, self.cells, Chassis(self.rig.joints, [disc]))

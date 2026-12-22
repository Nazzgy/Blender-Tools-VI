"""Offline contract for the measured vehicle rig generator."""

import unittest

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "Use Blender's Python")
class LayoutTests(unittest.TestCase):
    def test_outlet_side_uses_position_not_suffix(self):
        from blender_tools_vi.rig_layouts import select_outlets

        quad = {"exhaust": -0.61, "exhaust_2": -0.52, "exhaust_3": 0.61, "exhaust_4": 0.52}
        self.assertEqual(select_outlets(quad, "RIGHT"), ["exhaust_3", "exhaust_4"])
        self.assertEqual(select_outlets(quad, "LEFT"), ["exhaust", "exhaust_2"])
        self.assertEqual(select_outlets(quad, "NONE"), [])
        self.assertEqual(select_outlets({"exhaust": 0}, "AUTO"), ["exhaust"])
        with self.assertRaises(ValueError):
            select_outlets({"exhaust": 0.186, "exhaust_2": 0.185}, "BOTH")

    def test_exact_mounts(self):
        from blender_tools_vi.rig_layouts import WHEELS

        for key in ("wheel_lf", "wheel_lm1", "wheel_rm2", "wheel_lm3", "wheel_lr_inr", "wheel_rm1_inr"):
            self.assertIn(key, WHEELS)
        for key in ("wheel_turn_lf", "wheel_lm1_drive", "wheel_lm1_inr_drive", "wheel_lm4"):
            self.assertNotIn(key, WHEELS)

    def test_joint_roundtrip(self):
        from blender_tools_vi.vehicle_rig import Joint, Collider, Chassis, rotations
        from blender_tools_vi.geometry import Resource
        from blender_tools_vi.vehicle_writer import link

        hinge = Joint("door_dside_f", 0, np.eye(4), (0, 0, -1.25, 0, 0, 0), 0xD07F, 7)
        bones = [Joint("chassis", -1, np.eye(4)), Joint("bodyshell", 0, np.eye(4)), hinge]
        shapes = [
            Collider("A_door", "door_dside_f", 3, np.eye(4), (0.1, 1, 1), 2),
            Collider("Z_body", "chassis", 3, np.eye(4), (1, 2, 1), 10),
        ]
        buf = bytearray(1024)
        link(buf, 24, 272)
        setup = Chassis(bones, shapes)
        self.assertEqual(next(iter(setup.groups)), "chassis")
        setup.skeleton(buf, 272)
        r = Resource(buf, len(buf))
        self.assertEqual(list(rotations(r, 272).values()), [hinge.limits])
        self.assertEqual(r.u(r.ptr(r.ptr(296) + 40) + 160 + 64, "H"), 0xC07F)
        hinge.limits = (0, 0, 1.25, 0, 0, 0)
        with self.assertRaises(ValueError):
            Chassis(bones, shapes)

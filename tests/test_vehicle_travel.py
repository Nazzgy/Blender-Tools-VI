"""Clearance over steering and independent vertical wheel travel, in metres."""

import math
import unittest

try:
    import numpy as np
except ImportError:
    np = None


def chassis(center, half=(0.1, 0.1, 0.1), *, name="wheel_lf", offset=0.0, tilt=0.0):
    from blender_tools_vi.vehicle_rig import Chassis, Collider, Joint

    frame = np.eye(4)
    frame[:3, 3] = center
    c, s = math.cos(tilt), math.sin(tilt)
    frame[1:3, 1:3] = [[c, -s], [s, c]]
    wheel = np.eye(4)
    wheel[0, 3] = offset
    return Chassis(
        [Joint("chassis", -1, np.eye(4)), Joint("bodyshell", 0, np.eye(4)), Joint(name, 0, np.eye(4))],
        [
            Collider("rail", "chassis", 3, frame, half, 500),
            Collider("tyre", name, 8, wheel, (0.15, 0.5, 0.5), 30),
        ],
    )


@unittest.skipIf(np is None, "Use Blender Python")
class TravelTests(unittest.TestCase):
    def row(self, rig, steer=30, bump=0.075, droop=0.06):
        from blender_tools_vi.vehicle_travel import sweep

        (row,) = sweep(rig, math.radians(steer), bump, droop)
        if row["clearance_m"] is not None:
            self.assertLessEqual(row["lower_bound_m"], row["clearance_m"] + 1e-8)
            self.assertLessEqual(row["clearance_m"] - row["lower_bound_m"], 0.00051)
        return row

    def test_compression_and_droop(self):
        for z, travel, gap in ((0.63, 0.075, -0.045), (-0.68, -0.06, 0.02)):
            row = self.row(chassis((0, 0, z)))
            self.assertAlmostEqual(row["travel_m"], travel, delta=0.0001)
            self.assertAlmostEqual(row["clearance_m"], gap, delta=0.0001)

    def test_full_lock_and_rear(self):
        for name in ("wheel_lf", "wheel_rf_inr", "wheel_rm2", "wheel_rr"):
            front = name in ("wheel_lf", "wheel_rf_inr")
            row = self.row(chassis((0.45, 0, 0), (0.1, 1, 1), name=name))
            reach = 0.5 * 0.5 + 0.15 * math.cos(math.pi / 6) if front else 0.15
            self.assertAlmostEqual(row["clearance_m"], 0.35 - reach, delta=0.0005)
            self.assertAlmostEqual(abs(row["steer_deg"]), 30 if front else 0, delta=0.1)
            self.assertEqual(row["nearest_shape"], "rail")

    def test_worst_angle_between_straight_and_full_lock(self):
        # A long wall along X is closest at atan(width / radius).
        row = self.row(chassis((0, 0.617, 0), (1, 0.1, 1)), 40, 0, 0)
        expected = 0.517 - math.hypot(0.15, 0.5)
        self.assertLess(row["clearance_m"], 0)
        self.assertLessEqual(row["lower_bound_m"], expected + 1e-7)
        self.assertAlmostEqual(row["clearance_m"], expected, delta=0.0005)
        self.assertTrue(12 < abs(row["steer_deg"]) < 21)

    def test_turn_about_bone_and_not_disc_center(self):
        row = self.row(chassis((0.68, 0, 0), (0.1, 1, 1), offset=0.2))
        self.assertAlmostEqual(row["clearance_m"], 0.58 - 0.35 * math.cos(math.pi / 6) - 0.25, delta=0.0005)

    def test_authored_steering_pivot_has_priority_only_in_its_chain(self):
        from blender_tools_vi.vehicle_rig import Chassis, Joint

        base = chassis((0.54, 0, 0), (0.1, 1, 1))
        pivot = np.eye(4)
        pivot[0, 3] = -0.12
        joints = base.joints[:2] + [Joint("wheel_turn_lf", 0, pivot), Joint("wheel_lf", 2, np.eye(4))]
        rig = Chassis(joints, base.shapes)
        row = self.row(rig)
        self.assertEqual(row["pivot"], "wheel_turn_lf")
        self.assertAlmostEqual(row["clearance_m"], 0.56 - 0.27 * math.cos(math.pi / 6) - 0.25, delta=0.0005)
        rig = Chassis([*joints[:3], Joint("wheel_lf", 0, np.eye(4))], base.shapes)
        self.assertEqual(self.row(rig)["pivot"], "wheel_lf")

    def test_tilted_plate_and_interior_height(self):
        rig = chassis((0, 0.52, 0.023), (0.2, 0.01, 0.01), tilt=0.4)
        row = self.row(rig, 0, 0.3, 0.3)
        self.assertAlmostEqual(
            row["clearance_m"], 0.02 - 0.01 * (math.cos(0.4) + math.sin(0.4)), delta=0.0001
        )
        self.assertLess(abs(row["travel_m"] - 0.023), 0.02)

    def test_float32_aligned_axes_do_not_hide_a_rim_contact(self):
        from blender_tools_vi.vehicle_clearance import separation
        from blender_tools_vi.vehicle_travel import _turn

        rig = chassis((0, 0, 0), (0.1, 0.1, 0.01))
        box, wheel = rig.shapes
        theta = 0.6869779315005584
        c, s = math.cos(theta), math.sin(theta)
        rotation = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], dtype="f").astype(float)
        box.world[:3, :3] = wheel.world[:3, :3] = rotation
        box.world[:3, 3] = rotation @ [0.250350, 0.5998625, 0]
        sample = separation(_turn(wheel, np.zeros(3), -0.00075), box)[0]
        self.assertLess(sample, -0.00002)
        self.assertLessEqual(self.row(rig, math.degrees(0.001), 0, 0)["lower_bound_m"], sample)

    def test_near_contact_reports_uncertainty(self):
        rig = chassis((0, 0.1 + math.hypot(0.15, 0.5) - 0.00005, 0), (1, 0.1, 1))
        row = self.row(rig, 25, 0, 0)
        self.assertLess(row["lower_bound_m"], 0)
        self.assertEqual(self.row(chassis((0, 0.599999, 0)), 0, 0, 0)["clearance_m"], 0)

    def test_no_boxes_and_invalid_limits(self):
        rig = chassis((0, 0, 0.75))
        rig.shapes[0].bone = "wheel_lf"
        self.assertIsNone(self.row(rig)["clearance_m"])
        for options in ({"steer": 100}, {"bump": -0.1}, {"droop": float("nan")}):
            with self.assertRaises(ValueError):
                self.row(rig, **options)

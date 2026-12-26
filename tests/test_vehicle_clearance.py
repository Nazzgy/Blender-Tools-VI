"""Rest clearance of a finite tyre, in metres, using authored shapes only."""

import unittest
from math import cos, sin, sqrt

try:
    import numpy as np
except ImportError:
    np = None


def pose(x=0, y=0, z=0, angle=0):
    a, b = cos(angle), sin(angle)
    return np.array([[a, -b, 0, x], [b, a, 0, y], [0, 0, 1, z], [0, 0, 0, 1]], dtype=float)


def rig(box, half=(0.1, 0.1, 0.1), wheel=None):
    from blender_tools_vi.vehicle_rig import Chassis, Collider, Joint

    wheel = pose() if wheel is None else wheel
    return Chassis(
        [Joint("chassis", -1, pose()), Joint("bodyshell", 0, pose()), Joint("wheel_lf", 0, wheel)],
        [
            Collider("frame", "chassis", 3, box, half, 500),
            Collider("tyre", "wheel_lf", 8, wheel, (0.15, 0.5, 0.5), 30),
        ],
    )


@unittest.skipIf(np is None, "Use Blender Python")
class ClearanceTests(unittest.TestCase):
    def test_corner_needs_axial_and_radial_gap(self):
        from blender_tools_vi.vehicle_clearance import audit

        # Closest corner (0.18, 0.324, 0.432) gives 3 cm axial and 4 cm radial.
        box = pose(0.28, 0.424, 0.532)
        for world in (pose(), pose(1, -3, 0.1, 0.79)):
            result = audit(rig(world @ box, wheel=world))[0]
            self.assertAlmostEqual(result["clearance_m"], 0.05, places=7)

    def test_touch_overlap_and_separation(self):
        from blender_tools_vi.vehicle_clearance import audit

        for gap in (0, 0.001, -0.003):
            for box in (pose(0.25 + gap), pose(0, 0.6 + gap)):
                self.assertAlmostEqual(audit(rig(box))[0]["clearance_m"], gap, delta=1e-5)
        self.assertAlmostEqual(audit(rig(pose()))[0]["clearance_m"], -0.25, delta=1e-5)

    def test_tilted_long_box_passes_rim_without_touching(self):
        from blender_tools_vi.vehicle_clearance import audit

        # A long diagonal bar crosses both the axial and radial intervals, but
        # the two overlaps occur at different points. Its nearest face faces the rim.
        for gap in (0.025, 0, -0.01):
            shift = (0.02 + gap) / sqrt(2)
            box = pose(0.15 + shift, 0.5 + shift, 0, np.pi / 4)
            result = audit(rig(box, (0.02, 0.4, 0.1)))[0]
            self.assertAlmostEqual(result["clearance_m"], gap, delta=1e-5)

    def test_angled_edge_and_curved_surface(self):
        from blender_tools_vi.vehicle_clearance import audit

        # The tyre's radial normal is diagonal. The near box edge runs obliquely
        # across the cylinder side through x=0, with endpoints outside both caps.
        n = np.array([0, 0.6, 0.8])
        axis = np.array([0.8, 0.48, -0.36])
        tangent = np.cross(n, axis)
        for gap in (0.025, -0.01):
            box = pose()
            box[:3, :3] = np.column_stack((axis, (tangent + n) / sqrt(2), (n - tangent) / sqrt(2)))
            box[:3, 3] = n * (0.5 + gap + 0.1 * sqrt(2))
            result = audit(rig(box, (0.4, 0.1, 0.1)))[0]
            self.assertAlmostEqual(result["clearance_m"], gap, delta=1e-5)

    def test_ignore_brakes_and_own_box_report_offset_and_worst_overlap(self):
        from blender_tools_vi.vehicle_clearance import audit
        from blender_tools_vi.vehicle_rig import Chassis, Collider, Joint

        joint = Joint("wheel_lm2_inr", 0, pose(0.03, 0, 0.04))
        chassis = Chassis(
            [
                Joint("chassis", -1, pose()),
                Joint("bodyshell", 0, pose()),
                joint,
                Joint("brake_lf", 0, pose()),
            ],
            [
                Collider("floor", "chassis", 3, pose(0.24), (0.1, 0.2, 0.2), 500),
                Collider("arch", "bodyshell", 3, pose(0, 0.57), (0.1, 0.1, 0.2), 50),
                Collider("hub", joint.name, 3, pose(), (0.5, 0.5, 0.5), 2),
                Collider("rubber", joint.name, 8, pose(), (0.15, 0.5, 0.5), 30),
                Collider("rotor", "brake_lf", 8, pose(), (0.02, 0.3, 0.3), 2),
            ],
        )
        (result,) = audit(chassis)
        self.assertEqual((result["bone"], result["shape"]), (joint.name, "rubber"))
        self.assertAlmostEqual(result["pivot_error_m"], 0.05)
        self.assertEqual(result["nearest_shape"], "arch")
        self.assertAlmostEqual(result["clearance_m"], -0.03, delta=1e-5)

    def test_no_candidate_is_not_zero_clearance(self):
        from blender_tools_vi.vehicle_clearance import audit

        chassis = rig(pose())
        chassis.shapes[0].bone = "wheel_lf"
        (result,) = audit(chassis)
        self.assertIsNone(result["nearest_shape"])
        self.assertIsNone(result["clearance_m"])

    def test_tiny_gap_is_not_penetration(self):
        from blender_tools_vi.vehicle_clearance import audit

        for gap in (1e-6, -1e-6):
            corner = (0.5 + gap) / sqrt(2)
            box = pose(0, corner + 0.1, corner + 0.1)
            distance = audit(rig(box))[0]["clearance_m"]
            self.assertAlmostEqual(distance, max(gap, 0), places=8)

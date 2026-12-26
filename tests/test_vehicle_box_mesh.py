"""A triangulated rigid door retains its original rest pose, mass and inertia."""

import unittest
from dataclasses import replace

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "Use Blender Python")
class BoxMeshTests(unittest.TestCase):
    def setUp(self):
        from blender_tools_vi.vehicle_rig import Collider, Joint

        self.bones = [Joint("chassis", -1, np.eye(4)), Joint("bodyshell", 0, np.eye(4)),
                      Joint("door_dside_r", 0, np.eye(4)), Joint("wheel_lr", 0, np.eye(4))]
        self.frame = Collider("frame", "chassis", 3, np.eye(4), (.7, 2, .15), 990, "BODY")
        pose = np.eye(4)
        pose[:3, 3] = [-.9, -.6, .35]
        pose[:2, :2] = [[.8, .6], [-.6, .8]]
        self.door = Collider("door", "door_dside_r", 3, pose, (.027, .45, .35), 25, "BODY", triangle_box=True)
        self.disc = Collider("wheel", "wheel_lr", 8, np.eye(4), (.15, .41, .41), 40)

    def test_roundtrip(self):
        from blender_tools_vi.geometry import Resource
        from blender_tools_vi.vehicle_fragment import create
        from blender_tools_vi.vehicle_rig import Chassis, physical

        for half, margin in ((.009, .005), (.027, .014), (.05, .02), (.08, .04)):
            door = replace(self.door, half=(half, .45, .35))
            plain = replace(door, triangle_box=False)
            rig = Chassis(self.bones, [self.frame, door, self.disc])
            data = create("pickup", ".zft", rig)
            r = Resource(data, len(data))
            rig.verify(r)
            child = r.ptr(40) + 80
            b = r.ptr(child + 48)
            self.assertEqual(r.u(b + 16, "H"), 0x4304)
            self.assertEqual(r.u(b + 76), 0)
            self.assertEqual(r.u(r.ptr(b + 240), "Q"), 0x3056)
            self.assertFalse(any(r.array(r.ptr(b + 280), "B", 12)))
            self.assertAlmostEqual(r.u(b + 44, "f"), margin)
            self.assertAlmostEqual(r.u(b + 20, "f"), np.linalg.norm(door.half) * 1.0003 + .04)
            np.testing.assert_allclose(r.array(b + 96, "f", 4), [*physical(plain)[0], physical(plain)[1]])
            q = r.array(b + 144, "f", 3)
            for offset, inset in ((176, 0), (120, margin)):
                raw = r.array(r.ptr(b + offset), "h", 24).reshape(8, 3)
                self.assertTrue(np.all(raw.max(0) + raw.min(0) == 1))
                self.assertTrue(np.all(np.abs(np.abs(raw * q) - (np.array(door.half) - inset)) < 1.51 * q))
            for at in (b + 17, b + 76, b + 132, b + 144, b + 212, b + 288, r.ptr(b + 120),
                       r.ptr(b + 136), r.ptr(b + 176), r.ptr(b + 192), r.ptr(r.ptr(b + 200)),
                       r.ptr(b + 240), r.ptr(r.ptr(b + 264) + 24), r.ptr(b + 280) + 11):
                with self.subTest(at=at):
                    damaged = data.copy()
                    damaged[at] ^= 1
                    with self.assertRaises(ValueError):
                        rig.verify(Resource(damaged, len(damaged)))

    def test_reject_unsupported_owners_and_shapes(self):
        from blender_tools_vi.vehicle_rig import Chassis

        for c in (replace(self.disc, triangle_box=True), replace(self.door, bone="bodyshell"),
                  replace(self.door, surface="AUTO"), replace(self.door, half=(.0005, .45, .35))):
            with self.assertRaisesRegex(ValueError, "triangulated"):
                Chassis(self.bones, [self.frame, c])

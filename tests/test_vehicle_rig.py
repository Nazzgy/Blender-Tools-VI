"""Synthetic authored data exercises the writer without game resources."""

import unittest

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "Use Blender's Python")
class AuthoredChassis(unittest.TestCase):
    def test_known_tags_and_trie(self):
        from blender_tools_vi import vehicle_rig as vr

        self.assertEqual(vr.tag("wheel_lf"), 0x6D12)
        self.assertEqual(vr.tag("bodyshell"), 0xEAD1)
        names = ["chassis", "chassis_dummy", "chassis_sub", "wheel_lf", "wheel_rf", "custom_mount"]
        self.assertEqual(vr.read_names(vr.name_tree(names)), dict(zip(names, range(len(names)))))
        with self.assertRaises(ValueError):
            vr.name_tree(["a", "a"])

    def test_fresh_rig_and_bounds(self):
        from blender_tools_vi import vehicle_rig as vr, vehicle_writer as wr
        from blender_tools_vi.geometry import Resource

        v = bytearray(1024)
        wr.link(v, 24, 272)
        wr.link(v, 16, 544)
        wr.link(v, 32, 704)

        def translate(x, y, z):
            a = np.eye(4)
            a[:3, 3] = [x, y, z]
            return a

        rest = translate(0.1, 0.2, 0.3)
        rest[:2, :2] = [[0, -1], [1, 0]]
        bones = [
            vr.Joint("chassis", -1, np.eye(4)),
            vr.Joint("bodyshell", 0, rest),
            vr.Joint("custom_spindle", 1, translate(-0.75, 1.3, 0)),
        ]
        colliders = [
            vr.Collider("body", "chassis", 3, translate(0, 0, 0.2), (0.9, 2.1, 0.3), 900),
            vr.Collider("hub", "custom_spindle", 8, translate(-0.75, 1.3, 0), (0.1, 0.35, 0.35), 24),
        ]
        setup = vr.Chassis(bones, colliders)
        setup.write(v)
        # Shader and geometry sections are still appended after this stage.
        v.extend(bytes(16))
        r = Resource(v, len(v))
        setup.verify(r)
        self.assertEqual([x[0] for x in r.skeleton(272)], ["chassis", "bodyshell", "custom_spindle"])
        self.assertEqual(r.u(54, "H"), 2)
        with self.assertRaises(ValueError):
            vr.Chassis(bones, [])
        with self.assertRaises(ValueError):
            vr.Chassis(bones, [vr.Collider("wheel", "missing", 8, np.eye(4), (0.1, 0.3, 0.3), 15)])
        with self.assertRaises(ValueError):
            vr.Chassis(bones, [vr.Collider("wheel", "chassis", 8, np.eye(4), (0.1, 0.3, 0.4), 15)])
        v[r.ptr(r.ptr(272 + 24) + 64) + 2] = 10
        with self.assertRaises(ValueError):
            setup.verify(Resource(v, len(v)))

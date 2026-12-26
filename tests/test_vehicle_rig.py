"""Synthetic authored data exercises the writer without game resources."""

import math
import struct
import unittest

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "Use Blender's Python")
class AuthoredChassis(unittest.TestCase):
    def test_authored_collision_never_retains_an_incompatible_deformation_cage(self):
        from blender_tools_vi import vehicle_rig as vr, vehicle_writer as wr
        from blender_tools_vi.geometry import Resource

        v = bytearray(1024)
        wr.link(v, 24, 272)
        wr.link(v, 16, 544)
        # A new fragment has no group to inherit. An existing Base may also
        # carry an incompatible table of per-vertex and per-bone bindings.
        wr.link(v, 160, 704)
        wr.link(v, 232, 768)
        struct.pack_into("<I", v, 768, 1001)
        struct.pack_into("<I", v, 272 + 200, 1)
        struct.pack_into("<I", v, 272 + 256, 0x12340001)
        wr.link(v, 272 + 232, 980)
        v[980:985] = b"skel\0"
        rig = vr.Chassis(
            [vr.Joint("chassis", -1, np.eye(4)), vr.Joint("bodyshell", 0, np.eye(4))],
            [vr.Collider("cab", "chassis", 3, np.eye(4), (0.75, 1, 0.1), 35)],
        )
        rig.write(v)
        r = Resource(v, len(v))
        self.assertEqual(r.u(160, "Q"), 0)
        self.assertEqual(r.u(232, "Q"), 0)
        self.assertEqual(r.u(272 + 200), 0)
        self.assertEqual(r.u(272 + 256), 0)
        self.assertEqual(r.ptr(272 + 232), 980)
        self.assertEqual(r.u(r.ptr(32) + 8), wr.profiles.joaat("chassis"))
        wr.link(v, 160, 704)
        with self.assertRaisesRegex(ValueError, "deformation"):
            rig.verify(r)

    def test_composite_physics_uses_rotated_child_lanes_and_summed_volumes(self):
        from blender_tools_vi import vehicle_rig as vr, vehicle_writer as wr
        from blender_tools_vi.geometry import Resource

        v = bytearray(1024)
        wr.link(v, 24, 272)
        wr.link(v, 16, 544)
        wr.link(v, 32, 704)
        wheel = np.eye(4)
        wheel[:2, :2] = [[0, -1], [1, 0]]
        wheel[0, 3] = 3
        rig = vr.Chassis(
            [vr.Joint("chassis", -1, np.eye(4)), vr.Joint("bodyshell", 0, np.eye(4))],
            [
                vr.Collider("frame", "chassis", 3, np.eye(4), (1, 1, 1), 6),
                vr.Collider("tyre", "bodyshell", 8, wheel, (0.25, 0.5, 0.5), 3),
            ],
        )
        rig.write(v)
        r = Resource(v, len(v))
        arch = r.ptr(16)
        comp = r.ptr(arch + 32)
        tyre = r.ptr(40) + 80
        bound = r.ptr(tyre + 48)
        # Unit box contributes 4 to each lane. The tyre's Y lane becomes X
        # after a quarter turn. Parallel axes add 6*1² + 3*2² to Y and Z.
        inertia = np.array([4.375, 22.25, 22.25])
        np.testing.assert_allclose(r.array(tyre + 32, "f", 3), [0.25, 0.375, 0.25])
        np.testing.assert_allclose(r.array(comp + 80, "f", 3), [1, 0, 0])
        np.testing.assert_allclose(r.u(comp + 108, "f"), 8 + math.pi / 8)
        np.testing.assert_allclose(r.array(comp + 96, "f", 3), inertia / 9)
        np.testing.assert_allclose(r.array(arch + 64, "f", 4), [*inertia, 9])
        np.testing.assert_allclose(r.array(arch + 80, "f", 4), [*(1 / inertia), 1 / 9])
        for field in (
            bound + 20, bound + 44, bound + 96, bound + 108, tyre + 32, comp + 80,
            comp + 96, comp + 108, arch + 64, arch + 76, arch + 80, arch + 92,
        ):
            with self.subTest(field=field):
                corrupt = v.copy()
                struct.pack_into("<f", corrupt, field, -1)
                with self.assertRaises(ValueError):
                    rig.verify(Resource(corrupt, len(corrupt)))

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
        # A template can own another array at 0x100. The bone allocation
        # count belongs immediately before the new records wherever they land.
        sentinel = bytes(range(16))
        v[256:272] = sentinel
        setup.write(v)
        self.assertEqual(v[256:272], sentinel)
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

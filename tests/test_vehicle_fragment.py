"""Fragment creation from synthetic joints and shapes, without a game install."""

import unittest

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "Use Blender's Python")
class FreshFragmentTests(unittest.TestCase):
    def test_primitive_surfaces_only_change_the_bound_material(self):
        from dataclasses import replace
        from blender_tools_vi.geometry import Resource
        from blender_tools_vi.vehicle_fragment import create
        from blender_tools_vi.vehicle_rig import Chassis

        source = self.rig()
        frame, disc = source.shapes
        for suffix in (".zft", "_mid.zft", "_hi.zft"):
            for preset, expected in (("BODY", 0x3056), ("SIDE_GLASS", 0x364F), ("WINDSCREEN", 0x5DCC)):
                plain = create("pickup", suffix, source)
                rig = Chassis(source.joints, [replace(frame, surface=preset), disc])
                data = create("pickup", suffix, rig)
                r = Resource(data, len(data))
                at = r.ptr(r.ptr(40) + 48) + 76
                self.assertEqual(r.u(at), expected)
                self.assertEqual(plain[:at], data[:at])
                self.assertEqual(plain[at + 2:], data[at + 2:])
                data[at] ^= 1
                with self.assertRaisesRegex(ValueError, "surface"):
                    rig.verify(r)
        with self.assertRaisesRegex(ValueError, "surface"):
            Chassis(source.joints, [replace(frame, surface="INVALID")])

    def test_skeleton_counts_wheel_markers_and_rotational_limits(self):
        import struct

        from blender_tools_vi.geometry import Resource
        from blender_tools_vi.vehicle_fragment import create

        for limited in (False, True):
            rig = self.rig((0, 0, 0, 0.5, 0, 0) if limited else None)
            rig.joints[1].metadata = 7
            rig.joints[2].flags |= 8  # A muted constraint must clear stale flags.
            v = create("pickup", ".zft", rig)
            r = Resource(v, len(v))
            sk = r.ptr(r.ptr(24) + 24)
            hub = r.ptr(sk + 40) + 2 * 80
            self.assertEqual(r.u(sk + 118, "H"), 1 + limited)
            self.assertEqual(bool(r.u(hub + 64, "H") & 8), limited)
            self.assertEqual(r.u(hub + 66, "H"), 7 if limited else 3)
            struct.pack_into("<H", v, sk + 118, 0)
            with self.assertRaisesRegex(ValueError, "metadata count"):
                rig.verify(r)

    def test_group_and_child_allocation_headers(self):
        import struct

        from blender_tools_vi.geometry import Resource
        from blender_tools_vi.vehicle_fragment import create

        rig = self.rig()
        for suffix in (".zft", "_mid.zft", "_hi.zft"):
            v = create("pickup", suffix, rig)
            r = Resource(v, len(v))
            groups, children = r.ptr(32), r.ptr(40)
            self.assertEqual(groups % 16, 8)
            self.assertEqual(children % 16, 0)
            self.assertEqual(r.u(groups - 8, "Q"), r.u(52, "H"))
            self.assertEqual(r.u(children - 16, "Q"), r.u(54, "H"))
            self.assertEqual(r.u(children - 8, "Q"), 0)
            for offset in (groups - 8, children - 16, children - 8):
                with self.subTest(suffix=suffix, offset=offset):
                    damaged = v.copy()
                    struct.pack_into("<Q", damaged, offset, 1 << 32)
                    with self.assertRaisesRegex(ValueError, "physics allocation"):
                        rig.verify(Resource(damaged, len(damaged)))
            damaged = v.copy()
            struct.pack_into("<H", damaged, children + 72, len(rig.groups))
            with self.assertRaisesRegex(ValueError, "group index"):
                rig.verify(Resource(damaged, len(damaged)))

    def test_authored_wheel_contact_and_nonzero_damage_thresholds(self):
        from blender_tools_vi import vehicle_writer as wr
        from blender_tools_vi.vehicle_fragment import create
        from blender_tools_vi.vehicle_rig import Chassis, Collider, Joint

        mask = np.eye(4)
        mask[:3, 3] = [-.9, 1.8, -.45]
        rig = Chassis(
            [Joint("chassis", -1, np.eye(4)), Joint("bodyshell", 0, np.eye(4)), Joint("wheel_lf", 0, mask)],
            [Collider("rail", "chassis", 3, np.eye(4), (.5, 2, .15), 2000),
             Collider("front", "wheel_lf", 8, mask, (.2, .48, .48), 45)],
        )
        data = create("pickup", ".zft", rig)
        r = wr.Resource(data, len(data))
        for i in range(2):
            group = r.ptr(32) + 112*i
            self.assertEqual(r.u(group + 34, "H"), 65535)
            self.assertGreater(r.u(group + 48, "e"), 0)
            self.assertGreater(r.u(group + 50, "e"), 0)
            self.assertEqual(r.u(group + 104, "H"), i)
        self.assertEqual(r.u(r.ptr(r.ptr(40)+48)+76), 0)
        self.assertEqual(r.u(r.ptr(r.ptr(40)+80+48)+76), 0x317B)
        import struct
        struct.pack_into("<Q", data, r.ptr(r.ptr(r.ptr(24)+24)+40)-16, 0x1800006CFE)
        with self.assertRaisesRegex(ValueError, "allocation count"):
            rig.verify(r)

    def rig(self, limits=None):
        from blender_tools_vi.vehicle_rig import Chassis, Collider, Joint

        hub = np.eye(4)
        hub[:3, 3] = [-1, 1.5, -0.5]
        return Chassis(
            [
                Joint("chassis", -1, np.eye(4)),
                Joint("bodyshell", 0, np.eye(4)),
                Joint("custom_hub", 1, hub, limits),
            ],
            [
                Collider("frame", "chassis", 3, np.eye(4), (0.9, 2.4, 0.6), 900),
                Collider("tyre", "custom_hub", 8, hub, (0.15, 0.42, 0.42), 30),
            ],
        )

    def test_fragment_identity_and_authored_physics(self):
        from blender_tools_vi import vehicle_writer as wr
        from blender_tools_vi.profiles import joaat
        from blender_tools_vi.vehicle_fragment import create
        from tools.fragment_physics import limits

        angles = (0, 0, -0.5, 0, 0, 0.5)
        chassis = self.rig(angles)
        for suffix, label in (("_hi.zft", "truck_hi"), ("_mid.zft", "truck_mid"), (".zft", "truck")):
            with self.subTest(suffix=suffix):
                v = create("truck", suffix, chassis)
                self.assertIsInstance(v, bytearray)
                self.assertEqual(v, create("truck", suffix, chassis))
                v.extend(bytes(16))  # The renderer must still be free to append arrays.
                r = wr.read_resource(wr.finish_vehicle(v, bytearray(16), 0x1F62))
                p, u = r.ptr, r.u
                wr.identity(r, label)
                chassis.verify(r)
                self.assertEqual(u(256), 3)
                sk = p(p(24) + 24)
                first = p(sk + 40)
                # The release path walks back from the end of the array
                # using the 64-bit count preceding its first record.
                self.assertEqual(u(first - 16, "Q"), len(chassis.joints))
                self.assertEqual(u(first - 8, "Q"), 0)
                self.assertGreaterEqual(first - 16, p(sk + 32) + 8 * u(sk + 24))
                self.assertEqual((u(52, "H"), u(54, "H")), (2, 2))
                self.assertEqual(u(p(16) + 76, "f"), 930)
                self.assertEqual(u(p(32) + 112 + 8), joaat("custom_hub"))
                self.assertEqual(u(p(40) + 80 + 72, "H"), 1)
                self.assertEqual(u(p(p(40) + 80 + 48) + 16, "B"), 8)
                centre = r.array(128, "f", 3)
                for low, high in chassis.boxes:
                    corner = np.maximum(abs(low - centre), abs(high - centre))
                    self.assertLessEqual(np.linalg.norm(corner), u(140, "f") + 1e-5)
                for field in (56, 160, 240, 248):
                    self.assertEqual(u(field, "Q"), 0)
                drawable = p(24)
                group = p(drawable + 16)
                self.assertEqual(r.data[group : group + 128], bytes(128))
                self.assertEqual(u(drawable + 80, "Q"), 0)
                self.assertEqual(u(drawable + 176, "Q"), 0)
                parsed = limits(r, drawable, {joaat("custom_hub"): "custom_hub"})
                self.assertEqual(parsed["translation"], [])
                rotation, = parsed["rotation"]
                self.assertEqual(rotation["name"], "custom_hub")
                self.assertEqual(rotation["low"] + rotation["high"], angles)
                # The loader reads an optional transform array at +80 and
                # a name at +88. Angles here would be interpreted as pointers.
                joint_header = p(drawable + 144)
                self.assertGreaterEqual(p(joint_header + 48), joint_header + 112)
                self.assertEqual(r.data[joint_header + 72 : joint_header + 104], bytes(32))

    def test_no_limits_and_no_shared_buffers(self):
        from blender_tools_vi.geometry import Resource
        from blender_tools_vi.vehicle_fragment import create

        rig = self.rig()
        v = create("a" * 48, "_mid.zft", rig)
        other = create("a" * 48, "_mid.zft", rig)
        r = Resource(v, len(v))
        self.assertEqual(r.u(r.ptr(24) + 144, "Q"), 0)
        v[r.ptr(168)] = ord("b")
        self.assertNotEqual(v, other)

    def test_reject_bad_inputs(self):
        from blender_tools_vi.vehicle_fragment import create

        rig = self.rig()
        for args in (("bad.id", ".zft", rig), ("car", "_low.zft", rig), ("car", ".zft", None)):
            with self.subTest(args=args[:2]), self.assertRaises(ValueError):
                create(*args)

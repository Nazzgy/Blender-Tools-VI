"""Window projection and bindings from authored data, without external assets."""

import struct
import unittest

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "Use Blender Python")
class WindowTests(unittest.TestCase):
    def setUp(self):
        from blender_tools_vi.vehicle_rig import Collider, Joint

        self.bones = [
            Joint("chassis", -1, np.eye(4)),
            Joint("bodyshell", 0, np.eye(4)),
            Joint("door_dside_f", 0, np.eye(4)),
            Joint("window_lf", 2, np.eye(4)),
            Joint("windscreen", 0, np.eye(4)),
        ]
        self.colliders = [
            Collider("frame", "chassis", 3, np.eye(4), (0.8, 2, 0.1), 900, "BODY"),
            Collider("door", "door_dside_f", 3, np.eye(4), (0.06, 0.5, 0.3), 15, "BODY"),
            Collider("side", "window_lf", 3, np.eye(4), (0.02, 0.4, 0.25), 6, "SIDE_GLASS"),
            Collider("front", "windscreen", 3, np.eye(4), (0.65, 0.02, 0.25), 10, "WINDSCREEN"),
        ]
        self.tri = np.zeros((2, 3, 20))
        self.tri[:, :, :3] = np.array(
            [
                [-0.6, 0, -0.2],
                [0.6, 0, -0.2],
                [0.6, 0, 0.2],
                [-0.6, 0, 0.2],
            ]
        )[[[0, 1, 2], [0, 2, 3]]]
        self.tri[:, :, 4] = -1
        self.tri[:, :, 6:8] = self.tri[:, :, (0, 2)]
        self.tri[:, :, 8:] = 255

    def test_fragment_window_links(self):
        self._check_fragment_window_links(self.colliders, False)

    def test_mixed_cuboid_and_primitive_window_links(self):
        from dataclasses import replace

        # A triangulated door and side pane share the fragment with the
        # primitive chassis and windscreen. Pane order follows physics groups.
        colliders = [
            replace(c, triangle_box=True) if c.name in ("door", "side") else c
            for c in self.colliders
        ]
        self._check_fragment_window_links(colliders, True)

    def test_fixed_glass_triangle_contacts(self):
        from dataclasses import replace
        from blender_tools_vi.vehicle_rig import Chassis

        for bone, surface, material in (("windscreen", "WINDSCREEN", 0x84005DCC),
                                        ("windscreen_r", "SIDE_GLASS", 0x8400364F)):
            self.bones[4] = replace(self.bones[4], name=bone)
            fixed = replace(self.colliders[3], bone=bone, surface=surface, triangle_box=True)
            with self.subTest(bone=bone):
                self._check_fragment_window_links(self.colliders[:3] + [fixed], False, material)
                wrong = "SIDE_GLASS" if surface == "WINDSCREEN" else "WINDSCREEN"
                with self.assertRaisesRegex(ValueError, "triangulated"):
                    Chassis(self.bones, self.colliders[:3] + [replace(fixed, surface=wrong)], window_maps=True)

    def _check_fragment_window_links(self, colliders, mixed, fixed_material=None):
        from blender_tools_vi import (
            shader_plan as sp,
            vehicle_writer as wr,
            vehicle_windows as windows,
        )
        from blender_tools_vi.vehicle_rig import Chassis

        pool = sp.ImagePool("custom", 256)
        specs = [
            sp.MaterialPlan(
                None, role, (), {}, {"diffusetex": ("color", (0.2, 0.3, 0.4), 0.5)}, {}, None
            ).compile(pool)
            for role in ("STANDARD", "GLASS")
        ]
        side = self.tri[:, :, :].copy()
        side[:, :, [0, 1, 3, 4]] = self.tri[:, :, [1, 0, 4, 3]]
        side[:, :, 1] *= -1
        rig = Chassis(self.bones, colliders, window_maps=True)
        groups = {(0, 1): [self.tri], (1, 4): [self.tri], (1, 3): [side]}
        for suffix, lods in wr.BODIES:
            data, _ = wr.build_fresh(
                "custom", suffix, specs, pool.encoded, [groups] * len(lods), rig
            )
            r = wr.read_resource(data)
            rig.verify(r)
            rows = windows.verify(r, rig)
            self.assertEqual(len(rows), 2)
            contacts = []
            for index in range(4):
                bound = r.ptr(r.ptr(40) + 80 * index + 48)
                mesh = (mixed and index in (1, 3)) or (fixed_material is not None and index == 2)
                with self.subTest(suffix=suffix, child=index, mesh=mesh):
                    self.assertEqual(r.u(bound + 16, "B"), 4 if mesh else 3)
                    if mesh:
                        self.assertEqual(struct.unpack_from("<II", r.data, bound + 208), (8, 12))
                        self.assertEqual(r.u(bound + 288, "B"), 1)
                        indices = r.ptr(bound + 280)
                        self.assertEqual(r.data[indices : indices + 12], bytes(12))
                        self.assertEqual(r.u(bound + 76), 0)
                    material_at = r.ptr(bound + 240) if mesh else bound + 76
                    contacts.append(material_at)
                    if index < 2:
                        self.assertEqual(r.u(material_at), 0x3056)
                    if mesh:
                        broken = bytearray(data)
                        broken[16 + material_at] ^= 1
                        with self.assertRaises(ValueError):
                            rig.verify(wr.read_resource(broken))
            a = r.ptr(240)
            self.assertEqual(struct.unpack_from("<4sHH", r.data, a), (b"HWGV", 112, 2))
            for i, (bone, geometry, material) in enumerate(
                ((4, 1, fixed_material or 0x84005DCC), (3, 2, 0x8400364F))
            ):
                child = r.u(a + 12 + i * 8)
                self.assertEqual(child, i + 2)
                b = a + r.u(a + 16 + i * 8)
                self.assertEqual(
                    struct.unpack_from("<4sHH", r.data, b + 64), (b"CWGV", child, geometry)
                )
                c = r.ptr(40) + child * 80
                self.assertEqual(r.u(contacts[child]), material)
                g = r.ptr(32) + r.u(c + 72, "H") * 112
                self.assertEqual(r.u(g + 16, "H"), bone)
                self.assertEqual(r.u(g + 22, "H"), 1 if bone == 3 else 0)
                self.assertGreater(r.u(b + 76), 0)
                for off in (a, a + 8, b + 64, b + 68, b + 70, b + 76, b + 112, contacts[child] + 3):
                    broken = bytearray(data)
                    broken[16 + off] ^= 0x20
                    with self.assertRaises(ValueError):
                        windows.verify(wr.read_resource(broken), rig)
        with self.assertRaisesRegex(ValueError, "glass"):
            wr.build_fresh("custom", ".zft", specs, pool.encoded, [{(0, 1): [self.tri]}], rig)

    def test_refuse_missing_window_binding(self):
        from blender_tools_vi.vehicle_rig import Chassis

        with self.assertRaisesRegex(ValueError, "window"):
            Chassis(self.bones, self.colliders[:2], window_maps=True)
        self.colliders[2].bone = "door_dside_f"
        with self.assertRaisesRegex(ValueError, "window"):
            Chassis(self.bones, self.colliders, window_maps=True)

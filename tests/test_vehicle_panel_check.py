"""Independent deformation readback fixtures, without Blender or game data."""

import struct
import unittest

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "Use Blender Python")
class PanelReadback(unittest.TestCase):
    def setUp(self):
        from blender_tools_vi.geometry import Resource
        from blender_tools_vi import vehicle_writer as wr
        from tools import check_vehicle_deformation as checker

        self.checker = checker
        self.bones = [("chassis", -1), ("bonnet", 0), ("bonnet_mesh", 1), ("boot", 0)]
        self.q = q = 256
        v = bytearray(608)
        struct.pack_into("<8I", v, q, 675, 4, 5, 3, 2, 123, 0, 0)
        # One unit cube as parent. Two small bricks near the front and back.
        bits = np.array([[(i >> k) & 1 for k in (2, 1, 0)] for i in range(8)])
        root = bits[:, [1, 0, 2]].astype(float)
        root[:, 0] = 1 - root[:, 0]
        front = root * 0.25 + [0.25, 0.75, 0.25]
        rear = root * 0.25 + [0.25, 0, 0.25]
        nodes = np.vstack([root, front, rear, front, rear]).astype("<f4")
        cells = np.full((5, 16), 65535, dtype="<u2")
        cells[:, :8] = np.arange(40).reshape(5, 8)
        cells[:, 14:] = 0
        regions = [(7, 3, 8, 0, 1, 0, 0, 65535, 0, 65535, 65535)]
        for i, bone in enumerate([1, 3, 1, 3], 1):
            regions.append(
                (
                    40 if i <= 2 else 49,
                    2,
                    8,
                    8 * i,
                    1,
                    i,
                    bone,
                    0,
                    65535,
                    65535,
                    i + 2 if i <= 2 else i - 2,
                )
            )
        mapping = np.zeros((32, 4), "<u2")
        mapping[:, 1:] = np.rint(
            np.column_stack([nodes[8:, 1], 1 - nodes[8:, 0], nodes[8:, 2]]) * 65535
        )
        for offset, arr in [
            (48, np.array(regions, "<u2")),
            (64, nodes),
            (80, np.array([0] + [65535] * 4, "<u2")),
            (96, cells),
            (112, mapping),
            (296, np.zeros((5, 120), "u1")),
        ]:
            wr.table(v, q + offset, arr.tobytes(), len(arr))
        self.base = Resource(v, len(v))

    def regions(self):
        return self.checker.read_regions(self.base, self.q, self.bones)

    def test_passive_panel_motion(self):
        regions, nodes, cells, delta = self.regions()
        self.assertEqual(len(regions), 5)
        self.assertEqual(len(cells), 5)
        self.assertEqual(len(nodes), 40)
        np.testing.assert_array_equal(delta[8:24], delta[24:])
        np.testing.assert_allclose(delta[:, 1], -0.05 * nodes[:, 1], atol=1.0e-6)
        np.testing.assert_array_equal(delta[:, [0, 2]], 0)

    def test_bad_pair_and_parent_mapping(self):
        r = self.base
        for field, index in [
            (48, 22 + 20),
            (48, 66 + 6),
            (64, 24 * 12 + 3),
            (80, 2),
            (96, 3 * 32),
            (112, 0),
            (112, 5),
            (296, 120),
        ]:
            pos = r.ptr(self.q + field) + index
            with self.subTest(field=field, index=index):
                r.data[pos] ^= 1
                with self.assertRaises(ValueError):
                    self.regions()
                r.data[pos] ^= 1

    def test_virtual_label_cannot_straddle_graphics(self):
        from blender_tools_vi.geometry import Resource

        v = bytearray(512)
        struct.pack_into("<Q", v, 232, 0x50000000 + 396)
        v[396:401] = b"skel\0"
        self.checker.check_label(Resource(v, 401), 0)
        with self.assertRaisesRegex(ValueError, "label"):
            self.checker.check_label(Resource(v, 400), 0)

    def test_four_tiers_owner_ranges_and_motion(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from blender_tools_vi import shader_plan as sp, vehicle_writer as wr
        from blender_tools_vi.vehicle_rig import Chassis, Collider, Joint
        from blender_tools_vi.vehicle_damage import Grid

        def place(y):
            m = np.eye(4)
            m[1, 3] = y
            return m

        def triangle(y):
            tri = np.zeros((1, 3, 20))
            tri[0, :, :3] = [[-0.5, y, 0], [0.5, y, 0], [0.5, y, 0.4]]
            tri[0, :, 4] = -1
            tri[0, :, 6:8] = [[0, 0], [1, 0], [1, 1]]
            tri[0, :, 8:] = 255
            return tri

        limits = (0, 0, 0, 1.5, 0, 0)
        ch = Chassis(
            [
                Joint("chassis", -1, place(0)),
                Joint("bodyshell", 0, place(0)),
                Joint("bonnet", 0, place(1.7), limits),
                Joint("bonnet_mesh", 2, place(1.7)),
                Joint("boot", 0, place(-2.95), limits),
                Joint("wheel_lf", 0, place(1.8)),
            ],
            [Collider("frame", "chassis", 3, place(0), (1, 3, 0.7), 1000)],
        )
        pool = sp.ImagePool("custom", 512)
        plan = sp.MaterialPlan(
            None, "STANDARD", (), {}, {"diffusetex": ("color", (0.2, 0.3, 0.5))}, {}, None
        )
        specs = [plan.compile(pool)]
        for rear in (False, True):
            bounds = {"bonnet": [[-0.8, 1.7, -0.1], [0.8, 3.2, 0.6]]}
            if rear:
                bounds["boot"] = [[-0.8, -3.15, -0.1], [0.8, -2.85, 0.6]]
            grid = Grid(ch, [[-1, -3.2, -1], [1, 3.2, 1]], bounds)
            with self.subTest(rear=rear), TemporaryDirectory() as temp:
                folder = Path(temp)
                for suffix, lods in wr.BODIES:
                    groups = [
                        {
                            (0, owner): [triangle(y)]
                            for owner, y in [(1, 0), (2, 2.7), (3, 3.18), (4, -3), (5, 1.8)]
                        }
                        for _ in lods
                    ]
                    blob, _ = wr.build_fresh(
                        "custom", suffix, specs, pool.encoded, groups, ch, grid
                    )
                    (folder / ("custom" + suffix)).write_bytes(blob)
                report = self.checker.inspect(folder, "custom")
                for tier in report["levels"].values():
                    self.assertEqual(tier["cell_vertices"], 12 if rear else 9)
                    self.assertEqual(tier["panel_vertices"], 9 if rear else 6)
                    self.assertEqual(tier["panels"]["bonnet"]["vertices"], 6)
                    self.assertTrue(0.045 < tier["panel_max_shift_m"] <= 0.050001)
                    if rear:
                        self.assertEqual(tier["panels"]["boot"]["max_shift_m"], 0)
                path = folder / "custom_hi.zft"
                raw = bytearray(path.read_bytes())
                r = wr.read_resource(raw)
                models = r.ptr(r.ptr(24) + 80)
                changed = 0
                for model in r.pointers(models, r.u(models + 8, "H")):
                    for g in r.pointers(model + 8, r.u(model + 54, "H")):
                        if r.mesh(g)[2][20][0, 0] == 3:
                            # Same geometry and UVW, illegal primary cell.
                            rec = wr.deformation_records(r, g)
                            rec[:, 0] -= np.uint16(
                                grid.regions[1 + len(bounds)][5] - grid.regions[1][5]
                            )
                            changed += 1
                self.assertGreater(changed, 0)
                path.write_bytes(raw[:16] + r.data)
                with self.assertRaisesRegex(ValueError, "owner's region"):
                    self.checker.inspect(folder, "custom")

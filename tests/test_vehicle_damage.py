"""The deformation cage belongs to Base. Every tier references that same cage."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "Use Blender Python")
class DamageTests(unittest.TestCase):
    def setUp(self):
        from blender_tools_vi.vehicle_rig import Chassis, Collider, Joint
        from blender_tools_vi.vehicle_damage import Grid

        def place(y):
            m = np.eye(4)
            m[1, 3] = y
            return m

        self.ch = Chassis(
            [
                Joint("chassis", -1, place(0)),
                Joint("bodyshell", 0, place(0)),
                Joint("engine", 0, place(2.9)),
                Joint("boot", 0, place(-3.1)),
            ],
            [
                Collider("frame", "chassis", 3, place(0), (1, 3, 0.7), 1200),
                Collider("gate", "boot", 3, place(-3.1), (0.9, 0.06, 0.25), 30),
            ],
        )
        self.grid = Grid(self.ch, np.array([[-1.2, -3.2, -0.8], [1.1, 3.2, 1.2]]))

    def test_internal_boundaries_and_displaced_front(self):
        grid = self.grid
        rng = np.random.default_rng(4332)
        p = np.vstack([grid.nodes, rng.uniform(*grid.bounds, (2400, 3))])
        a = grid.bind(p)
        self.assertTrue(np.all(a[:, 0] < len(grid.cells)))
        np.testing.assert_allclose(grid.decode(a), p, atol=0.000015)
        altered = grid.nodes.copy()
        altered[altered[:, 1] == grid.bounds[1, 1], 1] -= 0.05
        test = grid.bind([[0, grid.bounds[1, 1], 0], [0, -2.95, 0], [0, 0, 0]])
        delta = grid.decode(test, altered) - grid.decode(test)
        np.testing.assert_allclose(delta[:, 1], [-0.05, 0, 0], atol=1e-6)
        with self.assertRaises(ValueError):
            grid.bind([[0, 8, 0]])
        with self.assertRaises(ValueError):
            grid.decode(np.array([[65535, 1, 2, 3]], dtype="<u2"))

    def test_serialized_grid_rejects_stale_positions_and_links(self):
        from blender_tools_vi import vehicle_fragment
        from blender_tools_vi.geometry import Resource

        data = vehicle_fragment.create("custom", ".zft", self.ch)
        self.grid.write(data, self.ch)
        r = Resource(data, len(data))
        p = r.ptr
        q = p(160)
        self.ch.verify(r, self.grid)
        self.assertEqual(r.u(q + 4), 4)
        self.assertEqual(r.u(p(q + 32) + 2 * 48, "H"), 513)
        gate = p(q + 32) + 3 * 48
        self.assertEqual(r.u(gate, "H"), 513)
        self.assertLess(r.u(gate + 8, "H"), len(self.grid.cells))
        self.assertEqual(r.u(p(q + 256) + 32), 6)
        with self.assertRaisesRegex(ValueError, "deformation"):
            self.ch.verify(r)
        for at in (
            q + 4,
            p(q + 32) + 48 + 10,
            p(q + 64),
            p(q + 96) + 16,
            p(q + 208),
            p(p(q + 256) + 40),
            p(p(q + 256) + 72),
            p(p(q + 240)) + 12,
            p(q + 192),
        ):
            with self.subTest(offset=at):
                copy = data.copy()
                copy[at] ^= 0x7F
                with self.assertRaises(ValueError):
                    self.ch.verify(Resource(copy, len(copy)), self.grid)

    def test_only_descendants_can_inherit_a_moving_chain_cell(self):
        from blender_tools_vi.vehicle_rig import Chassis, Joint
        from blender_tools_vi.vehicle_damage import Grid

        matrix = np.eye(4)
        matrix[1, 3] = 3.45
        rig = Chassis(self.ch.joints + [
            Joint("suspension_lf", 0, matrix),
            Joint("spacer_sus_lf", 4, matrix),
            Joint("wheel_lf", 5, matrix),
        ], self.ch.shapes)
        grid = Grid(rig, self.grid.bounds)
        poses = np.frombuffer(grid._markers, "<u2").reshape(-1, 24)
        self.assertEqual(list(poses[4:, 0]), [513, 512, 512])
        self.assertEqual(list(poses[5:, 4]), [65535, 65535])
        np.testing.assert_allclose(grid.decode(poses[4:5, 4:8])[0], matrix[:3, 3], atol=0.00005)

    def test_regions_cover_both_sides_at_y_thirds(self):
        from blender_tools_vi.vehicle_damage import Grid
        from blender_tools_vi.vehicle_impacts import _tables

        # Float32 tie rounding used to move both boundary rows out of the
        # middle zone, leaving no complete cells there on a six-row pickup.
        for length in (5.9, 6.2, 6.7, 7.94):
            high = length / 2
            cage = Grid(self.ch, [[-0.95, -high, -0.55], [1.12, high, 1.18]])
            _, _, areas, layers = _tables(cage.nodes, cage.cells)
            self.assertEqual(len(areas), 6)
            ids = np.concatenate([area[2] for area in areas])
            np.testing.assert_array_equal(np.sort(ids), np.arange(len(cage.nodes)))
            for vertices in layers:
                spans = vertices[cage.cells[:, 7], :3] - vertices[cage.cells[:, 0], :3]
                self.assertTrue(np.all(np.prod(spans, axis=1) < 0))

    def test_all_tiers_reference_the_same_authored_base(self):
        from blender_tools_vi import shader_plan as sp, vehicle_writer as wr
        from tools.check_vehicle_deformation import inspect

        pool = sp.ImagePool("custom", 512)
        plan = sp.MaterialPlan(None, "STANDARD", (), {}, {"diffusetex": ("color", (0.2, 0.3, 0.5))}, {}, None)
        specs = [plan.compile(pool)]
        tri = np.zeros((1, 3, 20))
        tri[0, :, :3] = [[-0.5, 0, 0], [0.5, 0, 0], [0.5, 0, 0.6]]
        tri[0, :, 4] = -1
        tri[0, :, 6:8] = [[0, 0], [1, 0], [1, 1]]
        tri[0, :, 8:] = 255
        with (
            TemporaryDirectory() as temp,
            patch.object(wr.archive, "library", side_effect=AssertionError("Game access")),
        ):
            for suffix, lods in wr.BODIES:
                groups = [{(0, 1): [tri], (0, 3): [tri]} for _ in lods]
                blob, checks = wr.build_fresh(
                    "custom", suffix, specs, pool.encoded, groups, self.ch, self.grid
                )
                r = wr.read_resource(blob)
                self.assertEqual(bool(r.u(160, "Q")), suffix == ".zft")
                (Path(temp) / ("custom" + suffix)).write_bytes(blob)
                self.ch.verify(r, self.grid if suffix == ".zft" else None)
                self.assertEqual(wr.verify(r, specs, pool.encoded, groups, checks, self.grid), 2 * len(lods))
                model = r.ptr(r.ptr(r.ptr(r.ptr(24) + 80)))
                body, gate = r.pointers(model + 8, 2)
                self.assertTrue(np.all(wr.deformation_records(r, body)[:, 0] < len(self.grid.cells)))
                self.assertTrue(np.all(wr.deformation_records(r, gate)[:, 0] == 0x8003))
                corrupt = wr.read_resource(bytearray(blob))
                wr.deformation_records(corrupt, body)[0, 0] = 0x8001
                with self.assertRaisesRegex(ValueError, "deformation"):
                    wr.verify(corrupt, specs, pool.encoded, groups, checks, self.grid)
            result = inspect(Path(temp), "custom")
            self.assertEqual(set(result["levels"]), {"High", "Mid", "Low", "Base"})
            for level in result["levels"].values():
                self.assertEqual(level["cell_vertices"], 3)
                self.assertEqual(level["rigid_vertices"], 3)
                self.assertEqual(level["max_shift_m"], 0)
            self.assertLess(result["marker_displacements_m"]["engine"], 0)
            # Mixing a rigid High with a deformable Base must be detected.
            high, _ = wr.build_fresh("custom", "_hi.zft", specs, pool.encoded, groups, self.ch)
            (Path(temp) / "custom_hi.zft").write_bytes(high)
            with self.assertRaisesRegex(ValueError, "cell"):
                inspect(Path(temp), "custom")

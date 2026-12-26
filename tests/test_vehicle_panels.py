"""Passive panel controls use separate coordinate maps and retain the opening pivot."""

import struct
import unittest

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "Use Blender Python")
class HingeGridTests(unittest.TestCase):
    def setUp(self):
        from blender_tools_vi.vehicle_rig import Chassis, Collider, Joint

        def place(y, z):
            m = np.eye(4)
            m[1:3, 3] = y, z
            return m

        self.chassis = Chassis(
            [
                Joint("chassis", -1, np.eye(4)),
                Joint("bodyshell", 0, np.eye(4)),
                Joint("bonnet", 0, place(1.3, 0.5), (0, 0, 0, 1, 0, 0)),
                Joint("bonnet_mesh", 2, place(1.3, 0.5)),
                Joint("boot", 0, place(-2.95, -0.1), (0, 0, 0, 1.5, 0, 0)),
            ],
            [Collider("frame", "chassis", 3, np.eye(4), (1, 3, 0.7), 1200)],
        )
        self.box = [[-1.1, -3.2, -0.8], [1.1, 3.2, 1.1]]
        self.panels = {
            "bonnet": [[-0.93, 1.45, 0.2], [0.93, 3.21, 0.65]],
            "boot": [[-0.8, -3.12, -0.15], [0.8, -2.91, 0.61]],
        }

    def test_paired_grid_bindings(self):
        from blender_tools_vi.vehicle_damage import Grid
        from blender_tools_vi.vehicle_fragment import create
        from blender_tools_vi.geometry import Resource

        grid = Grid(self.chassis, self.box, self.panels)
        buf = create("pickup", ".zft", self.chassis)
        grid.write(buf, self.chassis)
        r = Resource(buf, len(buf))
        p, u = r.ptr, r.u
        q = p(160)
        grid.verify(r, self.chassis)
        self.assertEqual(struct.unpack_from("<5I", buf, q), (675, 5, 5, 3, 2))
        self.assertEqual((u(q + 72, "H"), u(q + 104, "H"), u(q + 120, "H")), (248, 86, 164))
        self.assertEqual((u(q + 248, "H"), u(q + 304, "H")), (1, 5))
        regions = r.array(p(q + 48), "H", 55).reshape(-1, 11)
        self.assertEqual(list(regions[:, 0]), [7, 40, 40, 49, 49])
        self.assertEqual(list(regions[:, 5]), [0, 36, 52, 61, 77])
        self.assertEqual(list(regions[:, 10]), [65535, 3, 4, 1, 2])
        broken = buf.copy()
        broken[-1:] = b"skel\0"
        struct.pack_into("<Q", broken, p(24) + 232, 0x50000000 + len(buf) - 1)
        with self.assertRaisesRegex(ValueError, "deformation link"):
            grid.verify(Resource(broken, len(buf)), self.chassis)
        np.testing.assert_array_equal(r.array(p(q + 80) + 72, "H", 50), 65535)
        self.assertEqual(
            r.data[p(q + 112) : p(q + 112) + 656], r.data[p(q + 112) + 656 : p(q + 112) + 1312]
        )
        for i, marker, render in [
            (2, (1031, 0, 0, 1), (3, 61, 1, 0)),
            (3, (3, 2, 3, 65535), (3, 61, 65535, 2)),
            (4, (1031, 0, 0, 2), (4, 77, 2, 0)),
        ]:
            self.assertEqual(struct.unpack_from("<4H", buf, p(q + 32) + 48 * i), marker)
            self.assertEqual(struct.unpack_from("<4H", buf, p(p(232) + 32) + 8 * i), render)
        for owner, name, start, stop in (
            (2, "bonnet", 61, 77),
            (3, "bonnet", 61, 77),
            (4, "boot", 77, 86),
        ):
            pts = np.random.default_rng(owner).uniform(*self.panels[name], (1000, 3))
            rec = grid.bind(pts, owner)
            self.assertTrue(((rec[:, 0] >= start) & (rec[:, 0] < stop)).all())
            self.assertLess(grid.check(rec, pts, owner), 0.00001)
            moved = grid.nodes.copy()
            moved[moved[:, 1] == moved[:, 1].max(), 1] -= 0.05
            shift = grid.decode(rec, moved) - grid.decode(rec)
            np.testing.assert_allclose(shift[:, (0, 2)], 0, atol=1e-6)
            if name == "bonnet":
                self.assertGreater(np.ptp(shift[:, 1]), 0.04)
            else:
                np.testing.assert_allclose(shift[:, 1], 0, atol=1e-6)
            with self.assertRaises(ValueError):
                grid.check(grid.bind(pts), pts, owner)
        for at in (
            p(q + 48) + 42,
            p(q + 112),
            p(q + 96) + 61 * 32,
            p(q + 80) + 80,
            p(q + 296) + 120,
        ):
            bad = buf.copy()
            bad[at] ^= 1
            with self.assertRaises(ValueError):
                grid.verify(Resource(bad, len(bad)), self.chassis)

    def test_unsupported_panel_rejected(self):
        from blender_tools_vi.vehicle_damage import Grid

        with self.assertRaises(ValueError):
            Grid(self.chassis, self.box, {"wheel_lf": self.box})
        self.chassis.joints[2].limits = None
        with self.assertRaises(ValueError):
            Grid(self.chassis, self.box, self.panels)

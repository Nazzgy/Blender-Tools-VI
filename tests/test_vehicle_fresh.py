"""Exercise an authored export without a source directory, reference vehicle or archive."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "Use Blender Python")
class FreshVehicle(unittest.TestCase):
    def test_new_target_with_no_source(self):
        from blender_tools_vi import vehicle_writer as wr

        with TemporaryDirectory() as temp:
            path = Path(temp)
            wr.check_target(None, path / "new", "policetruck")
            for dest in (path, path / "missing" / "new"):
                with self.assertRaises(ValueError):
                    wr.check_target(None, dest, "policetruck")

    def test_no_template_or_game_read_for_any_lod(self):
        from blender_tools_vi import shader_plan as sp, vehicle_writer as wr
        from blender_tools_vi.vehicle_rig import Chassis, Collider, Joint

        pose = np.eye(4)
        pose[:3, 3] = [0, -2, 0.1]
        rig = Chassis(
            [Joint("chassis", -1, np.eye(4)), Joint("bodyshell", 0, np.eye(4)), Joint("boot", 0, pose)],
            [
                Collider("floor", "chassis", 3, np.eye(4), (0.8, 2.2, 0.2), 1234),
                Collider("tailgate", "boot", 3, pose, (0.7, 0.07, 0.3), 24),
            ],
        )
        pool = sp.ImagePool("policetruck", 512)
        plan = sp.MaterialPlan(None, "STANDARD", (), {}, {"diffusetex": ("color", (0.2, 0.3, 0.5))}, {}, None)
        specs = [plan.compile(pool)]
        tri = np.zeros((1, 3, 20), dtype="<f8")
        tri[0, :, :3] = [[-0.8, -2, 0], [0.8, -2, 0], [0.8, -2, 0.65]]
        tri[0, :, 4] = -1
        tri[0, :, 6:8] = [[0, 0], [1, 0], [1, 1]]
        tri[0, :, 8:] = np.arange(12) * 15
        with patch.object(wr, "build", side_effect=AssertionError("template build")), patch.object(
            wr.archive, "library", side_effect=AssertionError("game archive")
        ), patch.object(Path, "read_bytes", side_effect=AssertionError("disk input")):
            for suffix, lods in wr.BODIES:
                groups = [{(0, 2): [tri]} for _ in lods]
                blob, checks = wr.build_fresh("policetruck", suffix, specs, pool.encoded, groups, rig)
                r = wr.read_resource(blob)
                wr.identity(r, "policetruck" + suffix[:-4])
                self.assertEqual(list(r.drawables()), [r.ptr(24)])
                self.assertEqual(wr.verify(r, specs, pool.encoded, groups, checks), len(lods))
                rig.verify(r)
                self.assertEqual(r.u(160, "Q"), 0)
                self.assertEqual(r.u(54, "H"), 2)
                self.assertEqual(r.u(48), 0x10001)
                self.assertEqual(r.u(r.ptr(16) + 16), 2)
                self.assertEqual(r.u(216, "H"), 0xFFFF)
                draw = r.ptr(24)
                self.assertGreaterEqual(draw - r.ptr(16), 208)
                mesh_info = r.ptr(draw + 176)
                self.assertGreaterEqual(r.ptr(mesh_info) - mesh_info, 112)
                self.assertEqual(r.data[mesh_info+80:mesh_info+112], bytes(32))
                self.assertEqual(r.u(draw + 112, "f"), {"_hi.zft": 15., "_mid.zft": 30., ".zft": 9998.}[suffix])
                self.assertEqual(r.array(draw + 128, "I", 4).tolist(), [0xFF01] * len(lods) + [0] * (4 - len(lods)))

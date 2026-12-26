"""Synthetic fragments only. Exercise the standard sealed resource verification path."""

import struct
import unittest
from types import SimpleNamespace

try:
    import numpy as np
except ImportError:
    np = None


def fragment():
    from blender_tools_vi import vehicle_writer as wr

    v = bytearray(160)
    info, o, group, sk = [wr.alloc(v, n) for n in (16, 192, 32, 112)]
    wr.link(v, 8, info)
    v[info + 8 : info + 10] = b"\x02\x02"
    wr.link(v, 24, o)
    wr.link(v, o + 16, group)
    wr.link(v, o + 24, sk)
    bones = wr.alloc(v, 259 * 80)
    wr.link(v, sk + 40, bones)
    struct.pack_into("<H", v, sk + 108, 259)
    for i in range(259):
        wr.link(v, bones + 80 * i + 48, wr.alloc(v, f"bone{i}\0".encode()))
    shaders = [wr.alloc(v, 64) for _ in range(2)]
    for i, s in enumerate(shaders):
        struct.pack_into("<I", v, s, 100 + i)
        wr.link(v, s + 32, wr.alloc(v, 8))
    wr.table(v, group + 16, wr.pointers(shaders), 2)
    return v, bytearray(), SimpleNamespace(joints=range(259), box=np.array([[-2] * 3, [2] * 3]))


def triangle():
    a = np.zeros((1, 3, 20))
    a[0, 1, 0] = a[0, 2, 1] = 1
    a[:, :, 5] = 1
    a[:, :, 6:8] = a[:, :, :2]
    a[:, :, 8:] = np.arange(12) * 17
    return a


@unittest.skipIf(np is None, "Use Blender Python")
class VehicleMeshTests(unittest.TestCase):
    def build(self, levels):
        from blender_tools_vi import vehicle_mesh as mesh, vehicle_writer as wr

        v, phy, chassis = fragment()
        checks = mesh.draw_lists(v, phy, levels, chassis)
        r = wr.read_resource(wr.finish_vehicle(v, phy, 0x1F62))
        self.assertEqual(list(r.drawables()), [r.ptr(24)])
        specs = [(100, 0, {}, {}), (101, 0, {}, {})]
        self.assertEqual(wr.verify(r, specs, {}, levels, checks), sum(c[-1] for c in checks))
        return r, checks

    def test_gpu_declarations_and_views_for_both_uv_widths(self):
        a = triangle()
        b = a.copy()
        b[0, 0, 6] = 8.0
        r, _ = self.build([{(0, 1): [a]}, {(0, 258): [b]}])
        for slot in (0, 1):
            model = r.ptr(r.ptr(r.ptr(r.ptr(24) + 80 + 8 * slot)))
            self.assertEqual(r.u(model + 20), 259)
            self.assertEqual(r.u(model + 48, "H"), (0x3103, 0x3903)[slot])
            self.assertEqual(r.u(model + 52, "H"), 0x1FF)
            g = r.ptr(r.ptr(model + 8))
            self.assertEqual(r.u(g + 44), 259)
            vb, record = r.ptr(g + 8), r.ptr(g + 64)
            ib = r.ptr(record)
            for buf, kind, flags in ((vb, 9, 0x1601), (ib, 8, 0x1380)):
                self.assertEqual(struct.unpack_from("<HHI", r.data, buf + 12), (4, kind, flags))
                view = r.ptr(buf + 40)
                self.assertEqual(struct.unpack_from("<HHI", r.data, view + 16), (0x214, 0xFFFF, 0xFFFFFFFF))
            indices = r.ptr(ib + 24, True)
            self.assertEqual(struct.unpack_from("<III", r.data, indices), (0xC0020001, 1, 3))
            self.assertEqual(struct.unpack_from("<HHI", r.data, record + 8), (1, 1, 0x80000380))
            desc, data = r.ptr(vb + 64), r.ptr(vb + 24, True)
            self.assertEqual(r.u(data + 92), 0x200)
            self.assertEqual(r.u(desc + 312, "Q"), (3 << 10) | ((54, 58)[slot] << 2) | 1)
            # Semantic ID -> header word, channel width, format, low-byte tag.
            channels = {
                0: (0, 8, 16, 0x42), 4: (2, 4, 41, 0x21), 9: (11, 4, 24, 0x27),
                20: (8, 2, 57, 0), 24: (1, 4, 28, 0x26), 25: (12, 4, 28, 0x26),
                26: (13, 4, 28, 0x26), 28: (3, 8, 16, 0x42) if slot else (3, 4, 38, 0x28),
                29: (4, 4, 38, 0x28), 30: (14, 4, 38, 0x28), 31: (15, 4, 38, 0x28),
                33: (17, 8, 16, 0x42),
            }
            end = 128
            for k in range(52):
                off = r.u(desc + 4 * k)
                width, fmt = r.data[desc + 208 + k], r.data[desc + 260 + k]
                if k not in channels:
                    self.assertEqual((off, width, fmt), (128, 0, 0))
                    continue
                word, size, code, tag = channels[k]
                self.assertEqual((off, width, fmt), ((end + 3) & ~3, size, code))
                self.assertEqual(r.u(data + word * 4), (off // 2 << 8) | tag)
                end = off + 3 * size
            self.assertEqual(r.u(vb + 8) * 4, end)

    def test_model_flags_are_independent_of_small_skeleton_size(self):
        from blender_tools_vi import vehicle_mesh as mesh, vehicle_writer as wr

        v, phy, chassis = fragment()
        chassis.joints = range(17)
        r = wr.Resource(v, len(v))
        struct.pack_into("<H", v, r.ptr(r.ptr(24) + 24) + 108, 17)
        mesh.draw_lists(v, phy, [{(0, 1): [triangle()]}], chassis)
        r = wr.Resource(v, len(v))
        model = r.ptr(r.ptr(r.ptr(r.ptr(24) + 80)))
        self.assertEqual(r.u(model + 20), 17)
        self.assertEqual(r.u(model + 48, "H"), 0x3111)

    def test_rigid_seams_tiled_uv_and_lods(self):
        a = triangle()
        b = a.copy()
        b[0, 0, 6] = -12.25
        b[0, 1, 8] = 255
        r, checks = self.build([{(1, 258): [a, b], (0, 0): [a]}, {(0, 2): [a]}])
        self.assertEqual(checks, [(0, 1, 258, 0, 2), (0, 0, 0, 0, 1), (1, 0, 2, 0, 1)])
        xyz, _, channels = next(r.parts(r.ptr(24), 0))[1]
        self.assertEqual(len(xyz), 5)
        self.assertTrue(np.all(channels[4][:, 2] > 0.999))

    def test_meshlet_partition_keeps_every_triangle(self):
        a = triangle().repeat(65536, axis=0)
        _, checks = self.build([{(0, 1): [a]}])
        self.assertEqual(len(checks), 2)
        self.assertEqual(checks[1][3], checks[0][4])
        self.assertEqual(sum(row[-1] for row in checks), 65536)

    def test_split_model_at_255_without_duplicating_geometry(self):
        a = triangle()
        r, checks = self.build([{(0, i): [a] for i in range(256)}])
        o = r.ptr(24)
        lst = r.ptr(o + 80)
        models = r.pointers(lst, r.u(lst + 8, "H"))
        self.assertEqual([r.u(m + 54, "H") for m in models], [255, 1])
        ranges = r.ptr(r.ptr(o + 176) + 32)
        self.assertEqual(struct.unpack_from("<4H", r.data, ranges), (0, 255, 255, 256))
        info = r.ptr(o + 176)
        self.assertEqual(r.u(info + 24), 0x10001)
        self.assertEqual(struct.unpack_from("<2H", r.data, r.ptr(info + 16)), (0, 2))
        self.assertEqual([c[2] for c in checks], list(range(256)))

    def test_lod_ranges_address_models_not_geometries(self):
        from blender_tools_vi import vehicle_mesh as mesh

        a = triangle()
        r, _ = self.build([{(0, i): [a] for i in range(256)}, {(1, 0): [a], (1, 1): [a]}])
        info = r.ptr(r.ptr(24) + 176)
        lods = r.ptr(info + 16)
        self.assertEqual(r.u(info + 24), 0x20002)
        self.assertEqual(struct.unpack_from("<4H", r.data, lods), (0, 2, 2, 3))
        self.assertEqual(struct.unpack_from("<6H", r.data, r.ptr(info + 32)), (0, 255, 255, 256, 256, 258))
        mesh.verify_lod_ranges(r, 2)
        for field in (info + 24, info + 26, info + 40, info + 42, lods, lods + 2, lods + 4, lods + 6):
            with self.subTest(field=field):
                bad = bytearray(r.data)
                bad[field] ^= 1
                with self.assertRaisesRegex(ValueError, "LOD"):
                    mesh.verify_lod_ranges(mesh.Resource(bad, r.end), 2)

    def test_bad_inputs(self):
        from blender_tools_vi import vehicle_mesh as mesh

        a = triangle()
        for groups in ({}, {(0, 259): [a]}, {(2, 0): [a]}, {(0, 0): [a * np.nan]}):
            v, phy, chassis = fragment()
            with self.assertRaises(ValueError):
                mesh.draw_lists(v, phy, [groups], chassis)

"""A material upload must be recoverable from the output, including mip tails."""

import unittest

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "Use Blender Python")
class VehicleWriterTests(unittest.TestCase):
    def test_rigid_deformation_is_owner_plus_model_space_xyz(self):
        from blender_tools_vi import vehicle_writer as wr

        xyz = np.array([[-4.0, 0.0, 4.0], [-2.0, 1.0, 2.0], [0.35, -3.1, -0.13]])
        for bone in (0, 9, 40, 52, 258):
            records = wr.rigid_deformation(xyz, bone)
            self.assertEqual(records.dtype, np.dtype("<u2"))
            self.assertEqual(records.shape, (3, 4))
            self.assertEqual(records[0].tolist(), [32768 + bone, 0, 32768, 65535])
            self.assertEqual(records[1].tolist(), [32768 + bone, 16384, 40959, 49151])
            wr.check_deformation(records, xyz, bone)
            records[2, 0] ^= 1
            with self.assertRaisesRegex(ValueError, "owner"):
                wr.check_deformation(records, xyz, bone)
            records[2, 0] ^= 1
            records[2, 1] = 0
            with self.assertRaisesRegex(ValueError, "position"):
                wr.check_deformation(records, xyz, bone)

    def test_reject_copied_position_stream_and_out_of_range(self):
        from blender_tools_vi import vehicle_writer as wr
        from blender_tools_vi.meshlets import quantized

        points = np.array([[-0.8, -3.0, 0.2], [0.8, -3.0, 0.2], [0.8, -3.0, 0.7]])
        _, _, packed, decoded = quantized(points, np.array([[0, 1, 2]]))
        with self.assertRaisesRegex(ValueError, "owner"):
            wr.check_deformation(packed.view("<u2").reshape(-1, 4), decoded, 9)
        with self.assertRaises(ValueError):
            wr.rigid_deformation(points * 2, 9)

    def test_base_bounds_must_survive_noncontiguous_resource_blocks(self):
        from blender_tools_vi import vehicle_writer as wr
        import struct

        # 141 oriented boxes. Row 40, component at +0x20, is the first
        # dereference beyond the separately mapped 0xc0000-byte head.
        v = bytearray(0xC6840)
        wr.link(v, 8, 320)
        v[328:330] = bytes([2, 2])
        wr.link(v, 24, 64)
        wr.link(v, 64 + 176, 0x73930)
        wr.link(v, 0x73930 + 64, 0xBF360)
        struct.pack_into("<HH", v, 0x73930 + 72, 141, 141)
        self.assertEqual(0xBF360 + 40 * 80 + 32, 0xC0000)
        with self.assertRaisesRegex(ValueError, "block"):
            wr.check_span(len(v), 0xBF360, 141 * 80)
        phy = bytearray(0x21000)
        phy[-4:] = b"tail"
        result = wr.read_resource(wr.finish_vehicle(v, phy, 0x1F62))
        wr.check_span(result.end, 0xBF360, 141 * 80)
        wr.check_span(len(result.data) - result.end, 0x10000, 0x11000)
        self.assertEqual(result.data[result.end + 0x20FFC : result.end + 0x21000], b"tail")
        for i in range(141):
            self.assertLess(0xBF360 + i * 80 + 32, result.end & ~65535)

    def test_no_payload_space_in_tail_even_if_payload_ends_in_zeros(self):
        from blender_tools_vi import vehicle_writer as wr

        for n in (33, 65520, 65536, 65552, 65553, 200000):
            section = bytearray(b"X" * (n - 16) + bytes(16))
            before = bytes(section)
            wr.seal_section(section)
            self.assertEqual(section[:n], before)
            self.assertEqual(len(section) % 65536, 16)
            self.assertLessEqual(n, len(section) - 16)
            self.assertLessEqual(len(section) - n, 65535 + 16)

    def test_geometry_masks_have_fixed_stride_including_small_rigs(self):
        from blender_tools_vi import vehicle_writer as wr

        for size, bones in [(296, [2, 258, 295]), (17, [0, 3, 16])]:
            data = wr.rigid_masks(size, bones)
            self.assertEqual(len(data), 144 * len(bones))
            for i, bone in enumerate(bones):
                row = data[144 * i : 144 * (i + 1)]
                self.assertEqual(int.from_bytes(row, "little"), 1 | (1 << bone))
        with self.assertRaises(ValueError):
            wr.rigid_masks(296, [296])

    def test_reject_short_or_dirty_mask_table(self):
        from blender_tools_vi import vehicle_writer as wr
        import struct

        raw = bytearray(64 + 144 * 141)
        wr.link(raw, 40, 64)
        struct.pack_into("<I", raw, 20, 296)
        struct.pack_into("<H", raw, 54, 141)
        for i in range(141):
            raw[64 + 144 * i] = 5
        r = wr.Resource(raw, len(raw))
        wr.verify_masks(r, 0, 296, [2] * 141)
        raw[64 + 144 * 140 + 37] = 1  # bit 296, one past the last legal bone
        with self.assertRaises(ValueError):
            wr.verify_masks(r, 0, 296, [2] * 141)
        with self.assertRaises(ValueError):
            wr.verify_masks(wr.Resource(raw, 64 + 48), 0, 296, [2] * 141)

    def test_longer_name_relocates_both_names_and_the_physics_reference(self):
        import struct
        from blender_tools_vi import vehicle_writer as wr

        data = bytearray(544)
        wr.link(data, 16, 192)
        wr.link(data, 24, 256)
        wr.link(data, 168, 480)
        wr.link(data, 192 + 24, 480)
        wr.link(data, 256 + 168, 500)
        data[480:490] = b"old_hi\0abc"
        data[500:513] = b"old_hi.#ft\0xy"
        before = wr.Resource(bytes(data), len(data))
        wr.rename(data, before, "old_hi", "fordraptor_hi")
        wr.identity(wr.Resource(data, len(data)), "fordraptor_hi")
        self.assertEqual(data[487:490], b"abc")
        self.assertEqual(data[511:513], b"xy")
        self.assertNotIn(b"old_hi", data)
        self.assertEqual(data.count(struct.pack("<Q", wr.V + 544)), 2)
        broken = bytearray(before.data)
        wr.link(broken, 192 + 24, 500)
        with self.assertRaises(ValueError):
            wr.identity(wr.Resource(broken, len(broken)), "old_hi")

    def test_roundtrip(self):
        from blender_tools_vi import surface_codec as sc, textures

        for size in [(1, 1), (12, 8), (256, 256), (128, 512), (512, 64)]:
            for fmt in [71, 72, 77, 78, 83]:
                im = np.empty((*size, 4), dtype="B")
                im[:] = [64, 140, 230, 160 if fmt in (77, 78) else 255]
                if size[0] == 12:
                    with self.assertRaises(ValueError):
                        sc.encode(im, fmt)
                    continue
                mips, tail, raw = sc.encode(im, fmt)
                levels, n = textures.layout(size[1], size[0], fmt, 1, mips, tail)
                self.assertEqual(len(raw), n)
                for w, h, x, y, unit, ox, oy, length, start in levels:
                    buf = textures.untile(raw[start : start + length], x, y, unit, 1, ox, oy)
                    pixels = textures.blocks.decode(buf.reshape(-1, unit), fmt)
                    limit = 2 if fmt == 83 else 4
                    np.testing.assert_allclose(pixels[0, 0, :limit], im[0, 0, :limit], atol=5)

    def test_alpha_and_order(self):
        from blender_tools_vi import surface_codec as sc, textures

        im = np.zeros((128, 128, 4), "B")
        im[:64] = [255, 0, 0, 0]
        im[64:] = [0, 255, 0, 255]
        with self.assertRaises(ValueError):
            sc.encode(im, 72)
        count, tail, raw = sc.encode(im, 78)
        levels, _ = textures.layout(128, 128, 78, 1, count, tail)
        _, _, x, y, u, a, b, n, s = levels[0]
        tiled = textures.untile(raw[s : s + n], x, y, u, 1, a, b)
        dec = textures.blocks.decode(tiled.reshape(-1, u), 78)
        np.testing.assert_array_equal(dec[[0, -1], 0], im[[0, -1], 0])

    def test_header_and_output_guard(self):
        from blender_tools_vi import vehicle_writer as w
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for unsafe in ("../bad", "car/unsafe", "invalid name", "CON", ""):
                with self.assertRaises(ValueError):
                    w.check_target(root, root / "out", unsafe)
            with self.assertRaises(ValueError):
                w.check_target(root, root, "car")
        with self.assertRaises(ValueError):
            w.read_resource(bytes(80))
        img = w.resource_bytes(bytes(96), bytes(112), 0x1F62)
        r = w.read_resource(img)
        self.assertEqual(r.end, 96)
        with self.assertRaises(ValueError):
            w.read_resource(img[:-16])

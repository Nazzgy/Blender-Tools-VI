"""Synthetic pane data only. No external files or running Blender required."""

import unittest

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "Use Blender Python")
class ShatterMap(unittest.TestCase):
    def setUp(self):
        from blender_tools_vi import vehicle_shatter

        self.maps = vehicle_shatter

    def test_exact_row_offsets_runs_and_single_byte_stop(self):
        # The second row starts six bytes after the two-entry offset table.
        mask = np.array([[0, 12, 255, 37, 0, 0, 0], [1, 2, 255, 255, 255, 4, 0]], "u1")
        payload = bytes([0, 0, 6, 0, 1, 3, 12, 255, 37, 255, 0, 1, 1, 2, 5, 5, 4])
        self.assertEqual(self.maps.encode(mask), payload)
        np.testing.assert_array_equal(self.maps.decode(payload, 7, 2), mask)

    def test_literal_samples_empty_rows_and_offset_overflow(self):
        rng = np.random.default_rng(42)
        mask = rng.integers(0, 256, (50, 255), dtype=np.uint8)
        mask[0] = 255
        mask[1] = 0
        mask[2, ::2] = 255
        mask[3, 5:14] = 255
        mask[3, 21:63] = 255
        mask[4, :] = 0
        mask[4, -1] = 255
        view = mask[:, ::-1]
        np.testing.assert_array_equal(self.maps.decode(self.maps.encode(view), 255, 50), view)
        # Native maps can have a single omitted 255 between two runs.
        single = bytes([0, 0, 0, 0, 17, 2, 2, 99])
        np.testing.assert_array_equal(self.maps.decode(single, 3, 1), [[17, 255, 99]])
        for illegal in (
            np.ones((2, 256), "u1"),
            np.ones((2, 3)),
            np.empty((0, 2), "u1"),
            np.ones((3, 4, 1), "u1"),
            np.ones((260, 255), "u1"),
        ):
            with self.assertRaises(ValueError):
                self.maps.encode(illegal)

    def test_invalid_rows(self):
        np.testing.assert_array_equal(self.maps.decode(b"", 1, 1), [[0]])
        # A nonempty rectangle represents even fully blank scanlines.
        blank = np.zeros((3, 4), dtype=np.uint8)
        np.testing.assert_array_equal(self.maps.decode(self.maps.encode(blank), 4, 3), blank)
        for bad in (
            [1, 0, 0, 0, 4, 255],
            [0, 0, 3, 1, 0, 255],
            [0, 0, 0, 4, 1, 255],
            [0, 0, 0, 0, 4],
            [0, 0, 0, 0, 4, 255, 0],
            [0, 0, 0, 1, 2, 3, 1, 2, 4, 5],
            [0, 0, 0, 0, 1, 2, 2],
            [0, 0, 0, 0, 1, 2, 2, 5, 255],
            [0, 0, 255],
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.maps.decode(bytes(bad), 4, 1)
        for bad in (b"", bytes([0, 0, 0, 0]), bytes([0, 0, 255, 255, 0, 0, 1, 255])):
            with self.assertRaises(ValueError):
                self.maps.decode(bad, 5, 2)

    def test_distance_in_union_has_no_diagonal_seam(self):
        tri = np.array([[[0, 0], [18, 0], [18, 16]], [[0, 0], [0, 16], [18, 16]]], float)
        out = self.maps.mask_from_triangles(tri, 18, 16)
        self.assertEqual(out.shape, (16, 18))
        self.assertEqual(out.dtype, np.uint8)
        self.assertTrue(0 < out[0, 8] < 70)
        self.assertTrue(np.all(np.diff(out[:6, 8].astype(int)) > 0))
        self.assertTrue((out[5:-5, 5:-5] == 255).all())
        np.testing.assert_array_equal(out, out[::-1])
        np.testing.assert_array_equal(out, out[:, ::-1])
        np.testing.assert_array_equal(
            out, self.maps.mask_from_triangles(np.repeat(tri[:, ::-1], 2, 0), 18, 16)
        )
        np.testing.assert_array_equal(self.maps.decode(self.maps.encode(out), 18, 16), out)

    def test_clipping_and_winding(self):
        tri = np.array([[[-4, 0], [10, 0], [0, 10]]], float)
        mask = self.maps.mask_from_triangles(tri, 10, 10)
        self.assertGreater(mask[0, 0], 0)
        self.assertEqual(mask[9, 9], 0)
        self.assertTrue((mask[np.indices((10, 10)).sum(axis=0) > 9] == 0).all())
        for bad in (
            np.zeros((1, 3, 2)),
            np.empty((0, 3, 2)),
            np.full((2, 3, 2), np.nan),
            np.ones((3, 2)),
        ):
            with self.assertRaises(ValueError):
                self.maps.mask_from_triangles(bad, 8, 8)

    def test_separate_intervals_and_row_order(self):
        # A real hole between panes must remain zero, not an implicit white run.
        shape = np.array([[[0, 0], [12, 0], [12, 13]], [[0, 0], [0, 13], [12, 13]]], dtype=float)
        mask = self.maps.mask_from_triangles(np.vstack([shape, shape + [17, 0]]), 29, 16)
        self.assertTrue(np.all(mask[6, [5, 22]] == 255))
        self.assertFalse(mask[:, 12:17].any())
        self.assertFalse(mask[13:].any())
        self.assertTrue(mask[0, 2] > 0)
        np.testing.assert_array_equal(self.maps.decode(self.maps.encode(mask), 29, 16), mask)

"""Synthetic type-4 collision cuboids. No game files or Blender required."""

import struct
import unittest


class CuboidTests(unittest.TestCase):
    def test_closed_surface_and_volume(self):
        from blender_tools_vi.vehicle_triangles import encode_cuboid, verify_cuboid

        polygons, incidence = encode_cuboid()
        self.assertIsInstance(polygons, bytes)
        self.assertIsInstance(incidence, bytes)
        self.assertEqual((len(polygons), len(incidence)), (192, 16))
        verify_cuboid(polygons, incidence)
        rows = list(struct.iter_unpack("<4B6H", polygons))
        half = (2, 3, 5)
        points = [tuple(h if i & (1 << k) else -h for k, h in enumerate(half)) for i in range(8)]
        last = [None] * 8
        volume6 = 0
        for i, row in enumerate(rows):
            self.assertEqual(row[:4], (127, 0, 127, 0))
            ids = row[4:7]
            for j, v in enumerate(ids):
                last[v] = i
                other = rows[row[7 + j]]
                edge = other[7:].index(i)
                self.assertEqual((other[4 + edge], other[4 + (edge + 1) % 3]), (ids[(j + 1) % 3], v))
            a, b, c = (points[k] for k in ids)
            # Six times the signed volume of the tetrahedron with the origin.
            det = sum(a[j] * (b[j - 2] * c[j - 1] - b[j - 1] * c[j - 2]) for j in range(3))
            self.assertGreater(det, 0)
            volume6 += det
        self.assertEqual(volume6, 6 * 4 * 6 * 10)
        self.assertEqual(struct.unpack("<8H", incidence), tuple(last))

    def test_reject_bad_arrays(self):
        from blender_tools_vi.vehicle_triangles import encode_cuboid, verify_cuboid

        polygons, incidence = encode_cuboid()
        for p, ix in (
            (polygons[:-1], incidence), (polygons + b"\0", incidence),
            (polygons, incidence[1:]), (polygons, incidence + b"\0"),
            (None, incidence), (polygons, None),
        ):
            with self.assertRaises(ValueError):
                verify_cuboid(p, ix)
        for offset in range(16):
            with self.subTest(offset=offset):
                corrupt = bytearray(polygons)
                corrupt[offset] ^= 0x80
                with self.assertRaises(ValueError):
                    verify_cuboid(corrupt, incidence)
        corrupt = bytearray(polygons)
        corrupt[6:10] = polygons[8:10] + polygons[6:8]
        with self.assertRaisesRegex(ValueError, "winding"):
            verify_cuboid(corrupt, incidence)
        corrupt = bytearray(incidence)
        corrupt[polygons[4] * 2] = 0  # Incident, but not the last incident face.
        with self.assertRaisesRegex(ValueError, "incidence"):
            verify_cuboid(polygons, corrupt)

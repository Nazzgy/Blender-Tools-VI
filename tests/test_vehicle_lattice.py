"""Analytic box lattices, with no external assets."""

import struct
import unittest

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "Use Blender's Python")
class SolverRoot(unittest.TestCase):
    def setUp(self):
        from blender_tools_vi import vehicle_lattice as lattice
        from blender_tools_vi.geometry import Resource

        self.lattice = lattice
        self.q = 32
        self.v = bytearray(512)
        self.v[16] = self.v[288] = 77
        self.nodes = np.array(
            [(2 - x * 2, y * 3 - 1, z * 0.5) for y in range(3) for x in range(3) for z in range(2)],
            dtype="<f4",
        )
        self.cells = np.array([[i + j for j in (0, 1, 2, 3, 6, 7, 8, 9)] for i in (0, 2, 6, 8)], dtype="<u2")
        self.args = (self.q, self.nodes, self.cells, 180.0)
        initial = self.v.copy()
        lattice.write(self.v, *self.args)
        self.assertEqual(self.v[:272], initial[:272])
        self.assertEqual(self.v[288:512], initial[288:])
        self.r = Resource(self.v, len(self.v))
        self.base = self.r.ptr(272)

    def test_root(self):
        r, b = self.r, self.base
        self.lattice.verify(r, *self.args)
        self.assertEqual(self.v[b + 251], 1)
        self.assertEqual(r.u(b + 358, "H"), 0x59)
        for field, count in [(272, 1), (b, 18), (b + 80, 4), (b + 128, 4)]:
            self.assertEqual(struct.unpack_from("<HH", self.v, field + 8), (count, count))
        self.assertEqual(r.u(b + 280, "f"), 180)
        pts = r.array(r.ptr(b), "f", 72).reshape(-1, 4)
        np.testing.assert_array_equal(pts[:, :3], self.nodes)
        np.testing.assert_allclose(pts[:, 3], 0.1)
        for i in range(4):
            cell = r.ptr(b + 80) + 44 * i
            np.testing.assert_array_equal(r.array(cell, "H", 8), self.cells[i])
            self.assertEqual(r.u(cell + 16, "f"), 3)
        bends = r.ptr(b + 128)
        self.assertEqual(struct.unpack_from("<6H", self.v, bends), (6, 0, 8, 2, 10, 4))
        np.testing.assert_allclose(r.array(bends + 12, "f", 7), [0.5, 0, 2e-11 / 3, 0, 0, 1, 0])
        np.testing.assert_allclose(r.array(bends + 52, "f", 7), [1 / 3, 0, 1e-11, 0, 0, 1, 0])

    def test_reject_corruption(self):
        r, b = self.r, self.base
        for offset in (
            272,
            282,
            b,
            b + 8,
            b + 16,
            b + 280,
            b + 90,
            b + 136,
            b + 251,
            b + 358,
            b + 304,
            r.ptr(b),
            r.ptr(b) + 12,
            r.ptr(b + 80) + 44,
            r.ptr(b + 80) + 16,
            r.ptr(b + 80) + 20,
            r.ptr(b + 128) + 40,
            r.ptr(b + 128) + 20,
        ):
            with self.subTest(offset=offset):
                self.v[offset] ^= 32
                with self.assertRaises(ValueError):
                    self.lattice.verify(r, *self.args)
                self.v[offset] ^= 32

    def test_multi_layer_chassis(self):
        from blender_tools_vi.geometry import Resource

        nodes = np.array(
            [
                (x, y, z)
                for y in np.linspace(-3.1, 2.85, 7)
                for x in np.linspace(1.1, -1.1, 4)
                for z in np.linspace(-0.5, 1.1, 3)
            ],
            dtype="<f4",
        )
        cells = np.array(
            [
                [12 * y + 3 * x + z + k for k in (0, 1, 3, 4, 12, 13, 15, 16)]
                for y in range(6)
                for x in range(3)
                for z in range(2)
            ],
            dtype="<u2",
        )
        args = self.q, nodes, cells, 2642.0
        v = bytearray(512)
        self.lattice.write(v, *args)
        r = Resource(v, len(v))
        self.lattice.verify(r, *args)
        b = r.ptr(272)
        self.assertEqual(r.u(b + 136, "H"), 27)
        self.assertEqual(r.u(b + 251, "B"), 1)
        v[b + 251] = 0
        with self.assertRaisesRegex(ValueError, "hinge flag"):
            self.lattice.verify(r, *args)
        v[b + 251] = 1
        self.assertAlmostEqual(
            sum(r.u(r.ptr(b + 80) + 44 * i + 16, "f") for i in range(36)),
            5.95 * 2.2 * 1.6,
            places=5,
        )
        for i in range(27):
            ids = r.array(r.ptr(b + 128) + 40 * i, "H", 6)
            self.assertTrue(np.all(nodes[ids, 2] == -0.5))

    def test_invalid_input(self):
        for nodes, cells, mass in [
            (self.nodes, self.cells[:, ::-1], 10),
            (self.nodes * (1, 1, 0), self.cells, 10),
            (self.nodes, self.cells, 0),
            (self.nodes, self.cells, float("nan")),
            (self.nodes, self.cells + 1, 10),
        ]:
            with self.assertRaises(ValueError):
                self.lattice.write(bytearray(512), self.q, nodes, cells, mass)

    def test_single_cell_needs_no_bends(self):
        from blender_tools_vi.geometry import Resource

        nodes = self.nodes[self.cells[0]]
        cells = np.arange(8, dtype="<u2").reshape(1, 8)
        v = bytearray(512)
        self.lattice.write(v, self.q, nodes, cells, 10)
        r = Resource(v, len(v))
        self.lattice.verify(r, self.q, nodes, cells, 10)
        b = r.ptr(272)
        self.assertEqual(v[b + 128 : b + 144], bytes(16))
        self.assertEqual(v[b + 251], 0)
        v[b + 251] = 1
        with self.assertRaisesRegex(ValueError, "hinge flag"):
            self.lattice.verify(r, self.q, nodes, cells, 10)

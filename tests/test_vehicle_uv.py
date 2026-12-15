"""Preserve material boundaries, UV seams and signed resource coordinates."""
import struct
import unittest
from types import SimpleNamespace as Record

from blender_tools_vi.vehicle_uv import corners, encode_uv


class VehicleUV(unittest.TestCase):
    def test_channels(self):
        self.assertEqual(struct.unpack("<hh", encode_uv((-1.5, .25), 4)), (-12288, 6144))
        self.assertEqual(struct.unpack("<ff", encode_uv((12, -3), 8)), (12, 4))
        for uv in [(4, .5), (0, -3), (float("nan"), 0), (0, float("inf"))]:
            with self.assertRaises(ValueError):
                encode_uv(uv, 4)
        with self.assertRaises(ValueError):
            encode_uv((0, 0), 2)

    def test_shared_position(self):
        tris = [Record(material_index=m, vertices=(0, 1, 2), loops=(i, 1, 2))
                for i, m in [(0, 0), (3, 0), (0, 1)]]
        layer = Record(data=[Record(uv=uv) for uv in [(0, 0), (0, 1), (1, 0), (1, 1)]])
        mesh = Record(loop_triangles=tris, uv_layers=[layer], calc_loop_triangles=lambda: None)
        vertices, faces = corners(mesh)
        self.assertEqual(len(vertices), 7)
        self.assertEqual(faces[0][1:], faces[1][1:])
        self.assertNotEqual(faces[0][0], faces[1][0])
        self.assertEqual(vertices[faces[2][0]], (0, 1, ((0, 0),)))

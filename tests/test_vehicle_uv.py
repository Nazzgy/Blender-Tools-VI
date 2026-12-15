"""Preserve material boundaries, UV seams and signed resource coordinates."""
import struct
import unittest
from types import SimpleNamespace as Record

from blender_tools_vi.vehicle_uv import corners, encode_uv


class VehicleUV(unittest.TestCase):
    def test_constant_point_mapping(self):
        from blender_tools_vi.vehicle_uv import texture_uv_binding
        mesh = Record(uv_layers=[Record(name="Detail", active_render=False)])
        def link(source):
            return Record(is_linked=True, links=[Record(from_node=source)])
        inputs = {"Vector": link(Record(type="UVMAP", uv_map="Detail"))}
        for key, value in (("Scale", (.997, 1, 1)), ("Location", (.1, 0, 0)),
                           ("Rotation", (0, 0, 0))):
            inputs[key] = Record(is_linked=False, default_value=value)
        node = Record(inputs={"Vector": link(Record(type="MAPPING", vector_type="POINT", inputs=inputs))})
        self.assertEqual(texture_uv_binding(mesh, node), (0, (.997, 1), (.1, 0)))
        inputs["Rotation"].default_value = (0, 0, 1)
        with self.assertRaises(ValueError):
            texture_uv_binding(mesh, node)

    def test_texture_selects_named_layer_before_packing(self):
        from blender_tools_vi.vehicle_uv import texture_uv_index
        layers = [Record(name=name, active_render=i == 1) for i, name in
                  enumerate(["UVMap.005", "Default", "A", "B", "C", "Seat"])]
        mesh = Record(uv_layers=layers)
        vector = Record(is_linked=False, links=[])
        node = Record(inputs={"Vector": vector})
        self.assertEqual(texture_uv_index(mesh, node), 1)
        vector.is_linked = True
        source = Record(type="UVMAP", uv_map="Seat")
        vector.links = [Record(from_node=source)]
        self.assertEqual(texture_uv_index(mesh, node), 5)
        source.uv_map = "UVMap.005"
        self.assertEqual(texture_uv_index(mesh, node), 0)
        source.uv_map = "Missing"
        with self.assertRaises(ValueError):
            texture_uv_index(mesh, node)
        source.type = "MAPPING"
        with self.assertRaises(ValueError):
            texture_uv_index(mesh, node)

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

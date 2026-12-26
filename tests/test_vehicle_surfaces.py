"""Exercise authored surfaces using only generated images and empty resource pages."""

import unittest

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "Use Blender Python")
class SurfaceTests(unittest.TestCase):
    def test_selective_shared_damage_handles(self):
        from blender_tools_vi import shader_plan as sp, vehicle_surfaces as surfaces, vehicle_writer as wr

        pool = sp.ImagePool("example", 256)
        glass, paint, standard = [
            sp.MaterialPlan(None, role, (), {}, {slot: ("color", (.2, .3, .4))}, {}, None).compile(pool)
            for role, slot in (("GLASS", "diffusetex"), ("BODY", "lyr0diffusetex"), ("STANDARD", "diffusetex"))
        ]
        v, phy = self.pages()
        surfaces.write(v, phy, [glass, paint, glass], pool.encoded, damage_shaders={0, 1})
        r = wr.read_resource(wr.finish_vehicle(v, phy, 0x1F62))
        surfaces.verify_ownership(r)
        surfaces.verify_damage(r, {0, 1})
        self.assertEqual(r.u(r.ptr(r.ptr(r.ptr(24) + 16) + 8) + 56, "H"), 1)
        a, b, control = wr.shader_addresses(r)

        def ref(s, key):
            slot = dict(wr.params(r, s)[0])[key] // 4
            return wr.reference(r, s, slot)[1]

        self.assertEqual(r.u(ref(a, 0x1AB4AB97) + 8, "Q"), 0x9516591515734BBE)
        self.assertEqual(r.u(ref(b, 0x84D22F74) + 8, "Q"), 0xA30A0BF9B5171DAE)
        self.assertEqual(r.u(ref(control, 0x1AB4AB97) + 8, "Q"), 0x5D7A3A87CC19967D)
        self.assertEqual(r.u(ref(a, 0xC8E8C282) + 8, "Q"), r.u(ref(control, 0xC8E8C282) + 8, "Q"))
        for offset in (-8, 8):
            data = bytearray(r.data)
            data[ref(a, 0x1AB4AB97) + offset] ^= 1
            with self.assertRaisesRegex(ValueError, "damage"):
                surfaces.verify_damage(wr.Resource(data, r.end), {0, 1})
        for indices in ({0}, {-1}, {1}):
            with self.assertRaisesRegex(ValueError, "damage"):
                surfaces.write(*self.pages(), [standard], pool.encoded, damage_shaders=indices)

    def test_sampler_objects_are_private_even_with_duplicate_texture_names(self):
        from blender_tools_vi import shader_plan as sp, vehicle_surfaces, vehicle_writer as wr

        pool = sp.ImagePool("example", 256)
        plan = sp.MaterialPlan(None, "STANDARD", (), {}, {"diffusetex": ("color", (.1, .2, .3))}, {}, None)
        spec = plan.compile(pool)
        v, phy = self.pages()
        vehicle_surfaces.write(v, phy, [spec, spec], pool.encoded)
        r = wr.read_resource(wr.finish_vehicle(v, phy, 0x1F62))
        dictionary = r.ptr(r.ptr(r.ptr(24)+16)+8)
        self.assertEqual(r.u(dictionary+56, "H"), 1)
        obj, = r.pointers(dictionary+48, 1)
        names = {r.ptr(obj+48)}
        handles = {obj}
        for s in wr.shader_addresses(r):
            _, n = wr.params(r, s)
            for slot in range(n):
                ref = wr.reference(r, s, slot)
                if ref is None:
                    continue
                handle, label = ref
                self.assertNotIn(handle, handles)
                self.assertNotIn(label, names)
                self.assertEqual(r.u(label, "Q"), wr.V+label-11)
                self.assertEqual(r.u(label-16, "Q"), 6)
                names.add(label)
                handles.add(handle)
        self.assertEqual(len(names), 13)
    def pages(self):
        from blender_tools_vi import vehicle_writer as wr

        v = bytearray(640)
        wr.link(v, 8, 272)
        v[280:282] = bytes([2, 2])
        wr.link(v, 24, 288)
        wr.link(v, 288 + 16, 512)
        return v, bytearray()

    def test_preset_bindings_read_back_without_a_source_shader(self):
        from blender_tools_vi import archive, shader_plan as sp, vehicle_surfaces, vehicle_writer as wr

        pool = sp.ImagePool("example", 256)
        specs = []
        for role, (_, effect, _) in sp.PRESETS.items():
            layered = "2lyr" in effect
            prefix = "lyr0" if layered else ""
            maps = {
                prefix + "diffusetex": ("color", (0.25, 0.75, 0.5), 0.5),
                "lyr0normaltex" if layered else "bumptex": ("normal", (0.5, 0.5, 1.0)),
                "lyr0materialatex" if layered else "speculartex": ("surface", 0.1, 0.4),
            }
            values = {prefix + "fresnel": (0.25,), prefix + "bumpiness": (0.75,)}
            if layered:
                values["lyr0uvset"] = (1.0,)
            if role in sp.EMISSION:
                maps["emissivetex"] = ("color", (1.0, 0.0, 0.0))
                values["emissivemultiplier"] = (3.5,)
            plan = sp.MaterialPlan(None, role, (), {}, maps, values, None)
            specs.append(plan.compile(pool))
        v, phy = self.pages()
        vehicle_surfaces.write(v, phy, specs, pool.encoded)
        self.assertEqual(len(pool.encoded), 4)
        # An odd shader count leaves an 8-byte table tail until final sealing.
        r = wr.read_resource(wr.finish_vehicle(v, phy, 0x1F62))
        wr.verify_dictionary(r, pool.encoded)
        expected = [
            (effect, {slot: archive.name64(name) for slot, name in maps.items()})
            for effect, _, maps, _ in specs
        ]
        self.assertEqual(r.shaders(r.ptr(24)), expected)
        # Complete field counts, texture offset, total size, active map indices
        # and scalar byte offsets, independent of the declaration generator.
        layer = (23, 98, 360, 576, [0, 18, 13], [8, 12, 20], {1, 4, 5, 16})
        expected_layouts = {
            "standard_vehicle": (7, 50, 248, 336, [0, 3, 4], [28, 108], {2}),
            "standard_vehicle_2lyr": layer,
            "standard_vehicle_2lyr_cutout": layer,
            "standard_vehicle_2lyr_reflector": layer,
            "standard_vehicle_2lyr_decal": (23, 98, 360, 576, [15, 18, 12], [8, 12, 20], {1, 3, 4, 16}),
            "standard_vehicle_glass": (18, 90, 408, 584, [1, 9, 12], [24, 112], {7, 8}),
            "standard_vehicle_alpha": (14, 83, 392, 536, [0, 5, 8], [24, 112], {3, 4}),
            "standard_vehicle_emissive_layer": (8, 64, 328, 424, [0, 3, 4, 7], [100, 188, 24], {2}),
            "standard_vehicle_emissive_animated_bones": (
                7, 66, 328, 416, [0, 4, 5, 6], [100, 172, 24], {2, 3}
            ),
        }
        layouts = {sp.joaat(k): value for k, value in expected_layouts.items()}
        for pos, (effect, bucket, maps, values) in zip(wr.shader_addresses(r), specs, strict=True):
            slots, count, offset, size, indices, constants, empty = layouts[effect]
            self.assertEqual(r.u(pos + 4), 0x6D657461)
            self.assertEqual(r.u(pos + 24, "Q"), 2 if effect == sp.joaat("standard_vehicle_glass") else 0)
            self.assertEqual(r.u(pos + 57, "B"), bucket)
            self.assertEqual(r.u(pos + 60), 0xFF00 | (1 << bucket))
            params, n = wr.params(r, pos)
            self.assertEqual(n, slots)
            self.assertEqual(len(params), count)
            self.assertEqual(len(dict(params)), count)
            field = r.ptr(pos + 32)
            self.assertEqual(r.data[field:field+8], bytes((1, n, 0, 0, count, 0, 0, 8)))
            data = r.ptr(pos + 8)
            tex = r.ptr(pos + 16)
            self.assertEqual((tex - data, r.u(pos + 58, "H")), (offset, size))
            self.assertEqual(tex + n * 8 + 32, data + r.u(pos + 58, "H"))
            map_names = (
                ["lyr0diffusetex", "lyr0materialatex", "lyr0normaltex"]
                if sp.joaat("lyr0diffusetex") in maps else ["diffusetex", "speculartex", "bumptex"]
            )
            if sp.joaat("emissivetex") in maps:
                map_names.append("emissivetex")
            self.assertEqual([dict(params)[sp.joaat(key)] // 4 for key in map_names], indices)
            self.assertEqual([(dict(params)[key] >> 8) & 16383 for key in values], constants)
            for i, (slot, desc) in enumerate(params[:n]):
                self.assertEqual(desc, 4 * i)
                if i in empty:
                    self.assertIsNone(wr.reference(r, pos, i))
                    continue
                ref, key = wr.reference(r, pos, i)
                self.assertEqual(r.u(ref + 24, "Q"), 0)
                self.assertEqual(r.u(ref + 16), 0x980)
                self.assertEqual(tuple(r.array(ref + 60, "I", 3)), (0x10001, 0x100FF, 0x10000))
                if slot in maps:
                    self.assertEqual(r.u(key - 8), sp.joaat(maps[slot]))
                else:
                    self.assertEqual(r.u(key + 8, "Q"), 0x5D7A3A87CC19967D)
            end = data + 8
            for key, desc in params[n:]:
                self.assertEqual(desc & 255, 3)
                width = desc >> 22
                self.assertIn(width, (1, 2, 3, 4))
                at = r.ptr(data) + ((desc >> 8) & 16383)
                self.assertGreaterEqual(at, end)
                end = at + width * 4
                self.assertEqual((at - data - 8) // 16, (end - data - 9) // 16)
                self.assertLessEqual(end, tex)
                if key in values:
                    self.assertEqual(r.u(at, "f"), values[key][0])
                elif key in {sp.joaat(field) for field in ("lyr1uvscale", "lyr1uvset", "lyr1bumpiness")}:
                    self.assertTrue(np.all(r.array(at, "f", width) == 1))
                else:
                    self.assertEqual(r.data[at:end], bytes(width * 4))
            self.assertEqual(r.data[end:tex], bytes(tex - end))
            self.assertEqual(r.data[tex + n*8 : data + size], bytes(32))

    def test_reject_unsupported_and_incomplete_bindings_before_writing(self):
        from blender_tools_vi import shader_plan as sp, vehicle_surfaces

        pool = sp.ImagePool("small", 256)
        name = pool.add("color", (0.0, 0.0, 0.0))
        effect = sp.joaat("standard_vehicle")
        diffuse = sp.joaat("diffusetex")
        fresnel = sp.joaat("fresnel")
        maps = {diffuse: name}
        cases = [
            (0, 0, maps, {}),
            (effect, 2, maps, {}),
            (effect, 0, {}, {}),
            (effect, 0, {diffuse: "missing"}, {}),
            (effect, 0, {**maps, sp.joaat("lyr0normaltex"): name}, {}),
            (effect, 0, maps, {12345: (1.0,)}),
            (effect, 0, maps, {fresnel: (1.0, 2.0)}),
            (effect, 0, maps, {fresnel: (float("nan"),)}),
        ]
        for case in cases:
            with self.subTest(case=case):
                v, phy = self.pages()
                before = bytes(v)
                with self.assertRaises(ValueError):
                    vehicle_surfaces.write(v, phy, [case], pool.encoded)
                self.assertEqual(v, before)
                self.assertFalse(phy)
        v, phy = self.pages()
        with self.assertRaisesRegex(ValueError, "payload"):
            vehicle_surfaces.write(v, phy, [(effect, 0, maps, {})], {name: (4, 4, 72, 1, bytes(8))})
        vehicle_surfaces.write(v, phy, [(effect, 0, maps, {})], pool.encoded)
        with self.assertRaises(ValueError):
            vehicle_surfaces.write(v, phy, [(effect, 0, maps, {})], pool.encoded)

"""An added image must leave every existing key and its pixels intact."""
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

try:
    import numpy as np
except ImportError:
    np = None


def fixture():
    # One opaque BC1 tile and two spare directory regions.
    data = bytearray(1024)
    packed = zlib.compress(bytes(4096))
    struct.pack_into("<4sIQ", data, 0, b"RDS5", 3, (0x1600 << 48) | 8192)
    struct.pack_into("<QQQ", data, 16, 1, (256-len(packed)) << 52 | 1 << 30 | 8 << 26 | 3,
                     2 << 30 | 8 << 26 | 4)
    struct.pack_into("<4sIII", data, 256, b"ETPF", 634, 1, 4)
    struct.pack_into("<IIIIQQ4s", data, 272, 15 | 15 << 14 | 1 << 28,
                     (2 << 24) | (72 << 3), 1, 0, 40, 100, b"tail")
    data[768:768+len(packed)] = packed
    return bytes(data)


@unittest.skipIf(np is None, "Run with Blender's Python for NumPy")
class Dictionary(unittest.TestCase):
    def test_isolated_rebind(self):
        from blender_tools_vi.textures import Store
        from blender_tools_vi.vehicle_texture import append_bc1, rebind_bc1
        red = np.zeros((16,16,3), dtype=np.uint8)
        red[:,:,0] = 255
        source = append_bc1(fixture(), 40, 41, red)
        blue = red[:, :, ::-1]
        result = rebind_bc1(source, 40, fixture(), 40, blue)
        self.assertEqual(source[288:336], result[288:336])
        self.assertEqual(source[768:], result[768:len(source)])
        with tempfile.TemporaryDirectory() as root:
            p = Path(root) / "sample.ttpf"
            p.write_bytes(result)
            store = Store(p)
            np.testing.assert_array_equal(store.pixels(40)[0,0], [0,0,255,255])
            np.testing.assert_array_equal(store.pixels(41)[0,0], [255,0,0,255])
        with self.assertRaises(ValueError):
            rebind_bc1(source, 42, fixture(), 40, blue)

    def test_append(self):
        from blender_tools_vi.textures import Store
        from blender_tools_vi.vehicle_texture import append_bc1
        data = fixture()
        red = np.zeros((16,16,3), dtype=np.uint8)
        red[:,:,0] = 255
        result = append_bc1(data, 40, 41, red)
        self.assertEqual(result[768:1024], data[768:])
        self.assertEqual(result[336:340], b"tail")
        with tempfile.TemporaryDirectory() as root:
            p = Path(root) / "sample.ttpf"
            p.write_bytes(result)
            store = Store(p)
            np.testing.assert_array_equal(store.pixels(40)[0,0], [0,0,0,255])
            np.testing.assert_array_equal(store.pixels(41)[0,0], [255,0,0,255])

    def test_refuse(self):
        from blender_tools_vi.vehicle_texture import append_bc1
        data = fixture()
        for source,key,width in [(40,40,16), (40,39,16), (39,41,16), (40,41,8)]:
            with self.assertRaises(ValueError):
                append_bc1(data, source, key, np.zeros((16,width,3), dtype=np.uint8))
        dirty = bytearray(data)
        dirty[304+4] = 1
        with self.assertRaises(ValueError):
            append_bc1(bytes(dirty),40,41,np.zeros((16,16,3),dtype=np.uint8))

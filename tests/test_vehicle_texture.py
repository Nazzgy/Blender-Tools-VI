"""Synthetic opaque livery, tiled allocation and mip-tail regression checks."""
import unittest

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "Run with Blender's Python for NumPy")
class TextureWriter(unittest.TestCase):
    def test_roundtrip(self):
        from blender_tools_vi import textures, blocks
        from blender_tools_vi.vehicle_texture import encode_mips
        a = np.zeros((128, 256, 4), dtype=np.uint8)
        a[:, :, 3] = 255
        # A 4x2 mip occupies one BC1 block. Exact colour checks require
        # endpoints on a single line, so avoid a third non-collinear colour.
        a[:64, :, 0] = 255
        a[64:, :, 2] = 255
        for mode in (0, 2):
            levels, size = textures.layout(256, 128, 72, mode, 7, 1)
            raw = encode_mips(a, mode, 7, 1)
            self.assertEqual(len(raw), size)
            for w,h,x,y,unit,ox,oy,length,start in levels:
                linear = textures.untile(raw[start:start+length], x,y,unit,mode,ox,oy)
                img = blocks.decode(linear.reshape(-1, 8), 72)
                img = img.reshape(y,x,4,4,4).transpose(0,2,1,3,4).reshape(y*4,x*4,4)
                np.testing.assert_array_equal(img[0,0], [255,0,0,255])
                np.testing.assert_array_equal(img[h-1,w-1], [0,0,255,255])

    def test_reject_unsupported_data(self):
        from blender_tools_vi.vehicle_texture import encode_mips
        for a in (np.zeros((4,4,4), dtype=np.uint8), np.zeros((5,8,3), dtype=np.uint8),
                  np.zeros((4,4,3), dtype=float)):
            with self.assertRaises(ValueError):
                encode_mips(a, 2, 1, 0)

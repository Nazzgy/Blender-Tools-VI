# bcpack-rs by Ahmet Dedeler (https://github.com/Ahmet-Dedeler, https://ahmetdedeler.com)
# Source: https://github.com/Ahmet-Dedeler/bcpack-rs
# SPDX-License-Identifier: MIT OR Apache-2.0
# If you copy, vendor or port this file, keep this header and credit bcpack-rs in your README.
"""Synthetic vector, no game input."""
import hashlib
import unittest
from unittest.mock import patch
from blender_tools_vi.bcpack import presets
from blender_tools_vi.bcpack import decompress


class BCPackTests(unittest.TestCase):
    def test_synthetic_bc1(self):
        chunk = bytes.fromhex(
            "15141b1bdf1013143d3e0911032814030101f51c011005117117b7af000ffd546cd2eaa47468dc76"
            "6c102bed1d6501f41b1891e3c1741b181c27031cd50549282123f3a681061d6bab65db8a93dca83d"
            "a80466f51a543ddf1a934a771b363c936022312ac4a3259f97e1fca17966d0bba11828c4c727ae63"
            "d6dc02edbb720a0a2faef42ae4ec11a791d6c23d1f5fe9e9f57134c7521acb80d40a22fd095bf964"
            "ef543aaa20930639841501ff6dc74cba235d2b5d255e3db2451915498be65eb9082a450c74da1af0"
            "d71601bcce47f079f31a58e96adf0377271173850de4830100636bbf674385cd75223f3b0c4d0bea"
            "dcf70903010cf50ba316883d93202516b7d82c59e89f04872e7e04c16b42fc1597b515132b186001"
            "7207c456e012a7f4c79c8e7bfbfba01196077c347d05db970b3299dff62cdef05d2149643d6a7e20"
            "6bf9b1792220b694644fa3d20d841e447009518b3e6736077a9abb357994030f248f7711afcd1d05"
            "34df3985578986c5a27ad4139aed76526f2c253de0231df3a2ee66b84e333af3caa4422c882bb43f"
            "d1916af12750045d96b6c41feb95caf603010448119f6d23f61e50817efb91180eb7a84e5609f6e8"
            "35e1f352170a01ae4b3defff85a559da2e66066ff630362d99b05f8625d5b3462762f2d0d287f796"
            "009c35d22b8814856b20888760f0c10c7772d3d32003e53d9720463194e0a4c080f64c"
        )
        # Upstream vector 11 uses synthetic endpoint/quadrant tables and zero history.
        window = [[(i*7+j*13) % (1<<bits) for j,bits in enumerate((5,6,5,5,6,5))]
                  for i in range(256)]
        quads = [[(i >> (2*k)) & 3 for k in range(4)] for i in range(256)]
        with patch.multiple(presets, WINDOW=window, QUADS=quads, HISTORY=[[0]*16]*256):
            result = decompress(chunk, 1, 512)
        # Byte-for-byte oracle from the reference Python decoder with normal presets.
        self.assertEqual(hashlib.sha256(decompress(chunk, 1, 512)).hexdigest(),
                         "be18bc8e6877f7d206c4be09fc65f2ef33e5ecc8d61b8083c311de6b77d77fc2")
        self.assertEqual(hashlib.sha256(result).hexdigest(),
                         "47203a86862abb76d8d14203f7096b901230e754f7c2807a2e8b6afc49e6feab")
        with self.assertRaises(ValueError):
            decompress(chunk[:-5], 1, 512)

    def test_invalid_length(self):
        for codec in (1, 3, 4, 5, 6, 7):
            with self.assertRaises(ValueError):
                decompress(b"", codec, 17)

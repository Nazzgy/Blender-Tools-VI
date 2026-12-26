"""Synthetic, independently wound outer and inner vehicle glass triangles."""

import unittest

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "Use Blender Python")
class WindowColorTests(unittest.TestCase):
    def pane(self, horizontal, vertical):
        triangles = np.arange(120, dtype=np.float64).reshape(2, 3, 20)
        triangles[0, :, :3] = [(0, 0, 0), horizontal, vertical]
        triangles[1, :, :3] = triangles[0, ::-1, :3]
        # Artist normals are intentionally unrelated to winding.
        triangles[:, :, 3:6] = (1, 0, 0)
        return triangles

    def decoded(self, triangles):
        rows = triangles.reshape(-1, 20)
        return (
            rows[:, :3].astype("f"),
            np.arange(6, dtype="<u2").reshape(2, 3),
            {24 + j: rows[:, 8 + 4*j : 12 + 4*j].astype("B") for j in range(3)},
        )

    def test_six_panes_and_unrelated_attributes(self):
        from blender_tools_vi import vehicle_window_colors as colors

        for name, direction, rise, color, group in (
            ("windscreen", (-1, 0, 0), (0, -0.5, 1), 93, 0),
            ("windscreen_r", (1, 0, 0), (0, 0, 1), 97, 2),
            ("window_lf", (0, -1, 0), (0, 0, 1), 101, 1),
            ("window_lr", (0, -1, 0), (0, 0, 1), 103, 3),
            ("window_rf", (0, 1, 0), (0, 0, 1), 105, 1),
            ("window_rr", (0, 1, 0), (0, 0, 1), 107, 3),
        ):
            with self.subTest(name=name):
                triangles = self.pane(direction, rise)
                expected = triangles.copy()
                expected[:, :, 8] = color
                expected[0, :, 15] = 0
                expected[1, :, 15] = 1
                if name.startswith("window_"):
                    expected[:, :, 17] = 0
                expected[:, :, 18] = 255 if name == "windscreen" else 0
                expected[:, :, 19] = group
                colors.apply(triangles, name)
                np.testing.assert_array_equal(triangles, expected)
                colors.verify(*self.decoded(triangles), name)

    def test_wrong_side_or_pane_is_rejected(self):
        from blender_tools_vi import vehicle_window_colors as colors

        triangles = self.pane((0, -1, 0), (0, 0, 1))
        colors.apply(triangles, "window_lf")
        for channel, lane in ((24, 0), (25, 3), (26, 1), (26, 2), (26, 3)):
            xyz, faces, streams = self.decoded(triangles)
            streams[channel][:3, lane] ^= 1
            with self.assertRaises(ValueError):
                colors.verify(xyz, faces, streams, "window_lf")
        xyz, faces, streams = self.decoded(triangles)
        with self.assertRaises(ValueError):
            colors.verify(xyz, faces[:, ::-1], streams, "window_lf")
        del streams[25]
        with self.assertRaises(ValueError):
            colors.verify(xyz, faces, streams, "window_lf")

    def test_unknown_window_is_untouched(self):
        from blender_tools_vi import vehicle_window_colors as colors

        triangles = self.pane((1, 0, 0), (0, 1, 0))
        expected = triangles.copy()
        colors.apply(triangles, "window_roof")
        np.testing.assert_array_equal(triangles, expected)
        colors.verify(*self.decoded(triangles), "window_roof")

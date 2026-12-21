"""Regression test for the Raptor's inner bed. Run in Blender, in source metres."""
from mathutils.bvhtree import BVHTree
import numpy as np


def coverage(vertices, triangles):
    """Count gaps in a 5 mm grid on both inside walls, ignoring outward-facing panels."""
    v, f = np.asarray(vertices), np.asarray(triangles)
    p = v[f]
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    result = []
    for side in (-1, 1):
        tree = BVHTree.FromPolygons(v.tolist(), f[n[:, 0] * side < 0].tolist(), all_triangles=True)
        result.append(sum(tree.ray_cast((0, -2.906 + .005 * iy, 1.242 + .005 * iz),
                                        (side, 0, 0), .94)[0] is None
                          for iz in range(32) for iy in range(336)))
    return result


def self_test():
    v, f = [], []
    for side in (-1, 1):
        i = len(v)
        v.extend((side * .8, y, z) for y, z in [(-3, 1), (-1, 1), (-1, 1.5), (-3, 1.5)])
        f.extend(tuple(i + j for j in tri[:: -side]) for tri in [(0, 1, 2), (0, 2, 3)])
    assert coverage(v, f) == [0, 0]
    assert coverage(v, f[:2]) == [0, 10752]
    assert coverage(v, f[:2] + [tri[::-1] for tri in f[2:]]) == [0, 10752]


if __name__ == "__main__":
    self_test()

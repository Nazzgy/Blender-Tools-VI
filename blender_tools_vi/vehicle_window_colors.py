"""Experimental selectors for authored pickup glass, in model space (+Y forward).

The six pane classes follow observed vehicle color streams. Edge strips with
dedicated 2/3 selectors require separate topology and are not inferred here.
"""

import numpy as np


# Dominant COLOR0.R, COLOR2.A and outward direction. The windshield slopes up
# towards the cab. The rear screen and side windows are approximately vertical.
_PANES = {
    "windscreen": (93, 0, (0, 1, 1)),
    "windscreen_r": (97, 2, (0, -1, 0)),
    "window_lf": (101, 1, (-1, 0, 0)),
    "window_lr": (103, 3, (-1, 0, 0)),
    "window_rf": (105, 1, (1, 0, 0)),
    "window_rr": (107, 3, (1, 0, 0)),
}


def _lanes(name):
    red, group, _ = _PANES[name]
    yield 24, 0, red
    if name.startswith("window_"):
        yield 26, 1, 0
    yield 26, 2, 255 if name == "windscreen" else 0
    yield 26, 3, group


def _winding(xyz, name):
    if not np.isfinite(xyz).all():
        raise ValueError(f"{name}: invalid glass position")
    ab = xyz[:, 1] - xyz[:, 0]
    ac = xyz[:, 2] - xyz[:, 0]
    return np.cross(ab, ac) @ _PANES[name][2]


def apply(triangles, bone_name):
    """Set pane and face selectors in place before splitting shared corners."""
    if bone_name not in _PANES:
        return
    if triangles.ndim != 3 or triangles.shape[1:] != (3, 20):
        raise ValueError(f"{bone_name}: expected Nx3x20 glass triangles")
    dot = _winding(triangles[:, :, :3], bone_name)
    for channel, lane, value in _lanes(bone_name):
        triangles[:, :, 8 + 4 * (channel - 24) + lane] = value
    # COLOR1.A is zero outside and one inside. Keep ambiguous edge-on faces
    # on the existing interior setting instead of using smoothed normals.
    triangles[:, :, 15] = (dot <= 0)[:, None]


def verify(points, faces, streams, bone_name):
    """Check a single pane from Resource.mesh(), including both face windings."""
    if bone_name not in _PANES:
        return
    if (
        points.ndim != 2 or points.shape[1] != 3
        or faces.ndim != 2 or faces.shape[1] != 3 or not len(faces)
        or faces.dtype.kind not in "iu" or faces.min() < 0 or faces.max() >= len(points)
    ):
        raise ValueError(f"{bone_name}: invalid glass geometry")
    for channel in (24, 25, 26):
        if channel not in streams or streams[channel].shape != (len(points), 4):
            raise ValueError(f"{bone_name}: missing glass color stream {channel}")
    for channel, lane, value in _lanes(bone_name):
        if not np.all(streams[channel][:, lane] == value):
            raise ValueError(f"{bone_name}: incorrect glass selector in stream {channel}")
    sides = streams[25][faces, 3]
    if not np.all((sides == 0) | (sides == 1)) or not np.all(sides == sides[:, :1]):
        raise ValueError(f"{bone_name}: inconsistent glass face selectors")
    xyz = points[faces].astype(float)
    dot = _winding(xyz, bone_name)
    # Position quantization and the sliver repair in meshlets.quantized can
    # change the projected sign of nearly edge-on triangles. Only check the
    # sign if it exceeds the possible cross-product error of the two edges.
    ab = np.linalg.norm(xyz[:, 1] - xyz[:, 0], axis=1)
    ac = np.linalg.norm(xyz[:, 2] - xyz[:, 0], axis=1)
    edge_error = 2 * (0.00012 + max(np.ptp(points, axis=0)) / 65535)
    stable = np.abs(dot) > edge_error * (ab + ac + edge_error) * np.linalg.norm(_PANES[bone_name][2])
    if not np.array_equal(sides[stable, 0], dot[stable] < 0):
        raise ValueError(f"{bone_name}: glass face selector disagrees with winding")

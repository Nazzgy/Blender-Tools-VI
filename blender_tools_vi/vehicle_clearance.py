"""Rest-pose wheel diagnostics for authored rigid shapes, in metres.

Positive distances are Euclidean gaps. Negative distances estimate the shortest
translation out of overlap to within 0.01 mm for rigid transforms. A possible
overlap within that tolerance is reported as contact, never as penetration.
"""

from itertools import product
import math
import numpy as np

from .rig_layouts import WHEELS


_TOL = 1e-5
_CORNERS = np.array(list(product((-1, 1), repeat=3)))
_EDGE, _START = np.where(_CORNERS.T == -1)


def _edge_normals(centre, axes, half, width, radius):
    """Closest-point directions for the 12 segments, including their endpoints."""
    starts = centre + (_CORNERS[_START] * half) @ axes.T
    edges = (axes * (2 * half)).T[_EDGE]
    lo, hi = np.zeros(12), np.ones(12)
    # Squared distance to a convex solid is convex along each edge. Its derivative
    # has the sign of the edge dotted with the point minus its cylinder projection.
    for _ in range(50):
        t = (lo + hi) / 2
        delta = starts + edges * t[:, None]
        delta[:, 0] -= np.clip(delta[:, 0], -width, width)
        radial = np.linalg.norm(delta[:, 1:], axis=1)
        delta[:, 1:] *= (1 - radius / np.maximum(radial, radius))[:, None]
        down = (delta * edges).sum(axis=1) < 0
        lo = np.where(down, t, lo)
        hi = np.where(down, hi, t)
    return delta


def separation(wheel, box):
    """Signed gap and supporting normal from the tyre toward the box."""
    # Local X is the finite cylinder axis. Match vehicle_rig.physical's Z radius.
    width, _, radius = wheel.half
    basis = wheel.world[:3, :3].T
    centre = basis @ (box.world[:3, 3] - wheel.world[:3, 3])
    axes = basis @ box.world[:3, :3]
    half = np.asarray(box.half)

    def gap(directions):
        # Exact separation along each candidate axis, using the circular tyre.
        lengths = np.linalg.norm(directions, axis=1)
        keep = lengths > 1e-13
        n = directions[keep] / lengths[keep, None]
        box_support = np.abs(n @ axes) @ half
        tyre_support = width * np.abs(n[:, 0]) + radius * np.linalg.norm(n[:, 1:], axis=1)
        if not len(n):
            return -np.inf, None
        projection = n @ centre
        distances = np.abs(projection) - box_support - tyre_support
        best = int(distances.argmax())
        normal = basis.T @ n[best]
        return float(distances[best]), normal if projection[best] >= 0 else -normal

    # For penetration, an inscribed regular prism supplies a complete separating
    # axis set (both solids' face normals and every edge cross product). Its
    # support differs from the cylinder's by at most r * (1 - cos(pi / sides)).
    # The prism only supplies directions. We always evaluate the true supports.
    sides = max(8, math.ceil(math.pi * math.sqrt(radius / (2 * _TOL))))
    angles = 2 * math.pi * np.arange(sides) / sides
    normals = np.column_stack((np.zeros(sides), np.cos(angles), np.sin(angles)))
    axial = np.array([[1.0, 0, 0]])
    edges = np.vstack((axial, np.cross(axial, normals)))
    cross = np.cross(axes.T[:, None, :], edges).reshape(-1, 3)
    result = gap(np.vstack((axes.T, axial, normals, cross)))
    if result[0] < -_TOL:
        return result
    # For disjoint solids the closest box point is either inside a face
    # (normal already included above), on an edge or at a vertex. Intersecting
    # axial and radial projections alone do not prove a collision at the rim.
    edges = gap(_edge_normals(centre, axes, half, width, radius))
    return max(result, edges, key=lambda pair: pair[0])


def _clearance(wheel, box):
    result, _ = separation(wheel, box)
    if result < -_TOL:
        return result
    return result if result > 1e-12 else 0.0


def audit(chassis):
    """Report each wheel's centre offset and minimum signed gap to other owners.

    With no eligible box both nearest_shape and clearance_m are None. The
    minimum chooses the deepest overlap when multiple boxes intersect a tyre.
    """
    pivots = {joint.name: joint.world[:3, 3] for joint in chassis.joints}
    boxes = [shape for shape in chassis.shapes if shape.kind == 3]
    rows = []
    for wheel in chassis.shapes:
        if wheel.kind != 8 or wheel.bone not in WHEELS:
            continue
        candidates = ((_clearance(wheel, b), b.name) for b in boxes if b.bone != wheel.bone)
        distance, nearest = min(candidates, default=(None, None))
        rows.append(
            {
                "bone": wheel.bone,
                "shape": wheel.name,
                "pivot_error_m": float(np.linalg.norm(wheel.world[:3, 3] - pivots[wheel.bone])),
                "nearest_shape": nearest,
                "clearance_m": distance,
            }
        )
    return rows

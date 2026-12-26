"""Passive hinge grids. Each panel follows the chassis and has its own moving copy."""

import numpy as np

from .vehicle_writer import require


class Panel:
    def __init__(self, chassis, name, bounds, index, panel_count):
        require(name in ("boot", "bonnet") and name in chassis.ids, f"Unsupported panel: {name}")
        pivot = chassis.ids[name]
        joint = chassis.joints[pivot]
        require(
            joint.parent == 0 and joint.limits is not None,
            f"{name} needs a chassis hinge and limits",
        )
        self.name = name
        self.pivot = pivot
        self.primary = index
        self.secondary = index + panel_count
        self.owners = {pivot}
        mesh = chassis.ids.get(name + "_mesh")
        if mesh is not None:
            require(chassis.joints[mesh].parent == pivot, f"{name}_mesh must be a child of {name}")
            self.owners.add(mesh)
        bounds = np.asarray(bounds, dtype=float)
        require(
            bounds.shape == (2, 3) and np.isfinite(bounds).all() and (bounds[1] >= bounds[0]).all(),
            f"Invalid {name} panel bounds",
        )
        pts = np.vstack([bounds, *[chassis.joints[i].world[:3, 3] for i in sorted(self.owners)]])
        low, high = pts.min(0) - 0.002, pts.max(0) + 0.002
        # Hood +X,+Y,+Z and tailgate +X,+Z,-Y are both right handed.
        n = 4 if name == "bonnet" else 3
        self.dims = (n, n, 1)
        self.axes = [0, 1, 2] if name == "bonnet" else [0, 2, 1]
        origin, end = low.copy(), high.copy()
        if name == "boot":
            origin[1], end[1] = end[1], origin[1]
        axes = [np.linspace(origin[i], end[i], s + 1) for i, s in zip(self.axes, self.dims)]
        xyz = np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1).astype("<f4")
        rows = xyz.reshape(-1, 3)[:, self.axes]
        self.origin = rows[0].astype(float)
        self.pitch = (rows[-1].astype(float) - self.origin)[self.axes] / self.dims
        ids = np.arange(len(rows)).reshape(xyz.shape[:3])
        corners = ids[:-1, :-1, :-1].reshape(-1, 1) + ids[:2, :2, :2].ravel()
        # Native panel nodes are numbered on first use by a cell.
        order = np.unique(corners, return_index=True)[1].argsort()
        self.nodes = rows[order]
        self.cells = order.argsort()[corners].astype("<u2")
        self.first = None

    def bind(self, points):
        p = np.asarray(points, dtype=float)
        require(
            p.ndim == 2 and p.shape[1] == 3 and np.isfinite(p).all(), "Invalid panel coordinates"
        )
        uvw = (p - self.origin)[:, self.axes] / self.pitch
        require(
            np.all(uvw >= -1e-6) and np.all(uvw <= np.asarray(self.dims) + 1e-6),
            f"Position outside {self.name} grid",
        )
        cell = np.clip(np.floor(uvw).astype(int), 0, np.array(self.dims) - 1)
        out = np.empty((len(p), 4), dtype="<u2")
        out[:, 0] = self.first + np.ravel_multi_index(tuple(cell.T), self.dims)
        out[:, 1:] = np.rint(np.clip(uvw - cell, 0, 1) * 65535)
        return out

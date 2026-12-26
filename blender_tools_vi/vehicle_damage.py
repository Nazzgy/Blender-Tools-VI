"""Generate and validate one regular vehicle deformation cage from a scene.

The Base fragment owns the nodes. Slot 17 of each render LOD contains either
a cell and three local UNORM16 coordinates or a direct rigid joint record.
All geometry, markers and physics are in the same model-space rest frame.
"""

import math
import struct
import numpy as np

from . import vehicle_damage_bounds, vehicle_impacts, vehicle_lattice
from .profiles import joaat
from .vehicle_rig import quat
from .vehicle_writer import alloc, link, require, table

_BODY = {"chassis", "bodyshell", "chassis_lowlod"}
_MARKERS = {"engine", "fuel_tank", "overheat"}
_NONE = 65535
_HEADER_SIZE = 0x150


def _neighbors(dims):
    ids = np.arange(math.prod(dims)).reshape(dims)
    # Pairs of adjacent cells across the six faces, in local Y, -X, Z order.
    result = np.full((ids.size, 8), _NONE, dtype="<u2")
    for axis in range(3):
        layers = np.moveaxis(ids, axis, 0)
        result[layers[1:], 2 * axis] = layers[:-1]
        result[layers[:-1], 2 * axis + 1] = layers[1:]
    result[:, 6] = (result[:, :6] != _NONE).sum(axis=1)
    result[:, 7] = 0
    return result


class Grid:
    """Regular cells with increasing Y, decreasing X and increasing Z."""

    body_names = frozenset(_BODY)

    def __init__(self, chassis, mesh_bounds):
        self.body = {i for i, joint in enumerate(chassis.joints) if joint.name in _BODY}
        boxes = [b for c, b in zip(chassis.shapes, chassis.boxes) if c.kind == 3]
        require(
            any(c.kind == 3 and c.bone in {"chassis", "bodyshell"} for c in chassis.shapes),
            "Damage grid needs a box on chassis or bodyshell",
        )
        points = np.asarray(mesh_bounds, dtype=float)
        require(
            points.shape == (2, 3) and np.isfinite(points).all() and (points[0] <= points[1]).all(),
            "Invalid deformation mesh bounds",
        )
        # A runtime hit on a moving joint walks up its 0x200 ancestors and
        # reads a cell from the top of the chain. Rigid mesh weights do not
        # supply that cell. Bind the pivot once and let descendants follow.
        moving = {i for i, j in enumerate(chassis.joints) if j.name not in _BODY | {"overheat", "fuel_tank"}}
        self.anchors = {i for i in moving if chassis.joints[i].parent not in moving}
        self.moving = moving
        pivots = [
            j.world[:3, 3] for i, j in enumerate(chassis.joints)
            if j.name in _BODY | _MARKERS or i in self.anchors
        ]
        pts = np.vstack([points, *boxes, *pivots])
        # Include quantization drift at both ends of a boundary cell.
        self.bounds = np.array([pts.min(0) - 0.002, pts.max(0) + 0.002], dtype="<f4")
        low, high = self.bounds.astype(float)
        require(
            np.isfinite(self.bounds).all() and np.max(np.abs(self.bounds)) <= 4.01,
            "Experimental damage grid supports vehicles within +/-4 m",
        )
        self.dims = (max(5, round(high[1] - low[1])), 3, 2)
        ny, nx, nz = self.dims
        y, x, z = np.meshgrid(
            np.linspace(low[1], high[1], ny + 1),
            np.linspace(high[0], low[0], nx + 1),
            np.linspace(low[2], high[2], nz + 1),
            indexing="ij",
        )
        self.nodes = np.column_stack([x.ravel(), y.ravel(), z.ravel()]).astype("<f4")
        ids = np.arange(len(self.nodes), dtype="<u2").reshape(y.shape)
        self.cells = ids[:-1, :-1, :-1].reshape(-1, 1) + ids[:2, :2, :2].ravel()
        self.origin = self.nodes[0].astype(float)
        self.pitch = (self.nodes[-1].astype(float) - self.origin) / [nx, ny, nz]
        self.mass = math.fsum(c.mass for c in chassis.shapes)
        self._topology = np.column_stack([self.cells, _neighbors(self.dims)]).astype("<u2")
        xyz = self.nodes[self.cells]
        self._boxes = np.column_stack([xyz.min(1)[:, [0, 1, 2, 0]], xyz.max(1)[:, [0, 1, 2, 0]]])
        self._markers = self._pose(chassis)

    def bind(self, points):
        p = np.asarray(points, dtype=float)
        require(
            p.ndim == 2
            and p.shape[1] == 3
            and np.isfinite(p).all()
            and np.all(p >= self.bounds[0])
            and np.all(p <= self.bounds[1]),
            "Position outside deformation cage",
        )
        uvw = ((p - self.origin) / self.pitch)[:, [1, 0, 2]]
        cell = np.clip(np.floor(uvw).astype(int), 0, np.array(self.dims) - 1)
        out = np.empty((len(p), 4), dtype="<u2")
        out[:, 0] = np.ravel_multi_index(tuple(cell.T), self.dims)
        out[:, 1:] = np.rint(np.clip(uvw - cell, 0, 1) * 65535)
        return out

    def decode(self, records, positions=None):
        require(
            records.ndim == 2
            and records.shape[1] == 4
            and records.dtype.kind == "u"
            and np.all(records[:, 0] < len(self.cells)),
            "Invalid deformation cell",
        )
        xyz = self.nodes if positions is None else positions
        corners = xyz[self.cells[records[:, 0]]].astype(float)
        for t in (records[:, 3], records[:, 2], records[:, 1]):
            corners = corners[:, ::2] + (corners[:, 1::2] - corners[:, ::2]) * (t[:, None, None] / 65535)
        return corners[:, 0]

    def check(self, records, points):
        require(len(records) == len(points), "Invalid deformation record count")
        error = np.linalg.norm(self.decode(records) - points, axis=1)
        require(
            np.all(error <= np.linalg.norm(self.pitch) / 131070 + 1.0e-6)
            and np.array_equal(records, self.bind(points)),
            "Invalid deformation coordinates",
        )
        return float(error.max(initial=0))

    def _pose(self, chassis):
        out = bytearray()
        for i, joint in enumerate(chassis.joints):
            center = joint.world[:3, 3]
            coords = (_NONE, 0, 0, 0)
            if not i:
                flags, owner, root = 0, _NONE, 0
            elif i in self.body or joint.name in _MARKERS or i in self.anchors:
                flags, owner, root = 513 if i in self.moving else 1, 0, _NONE
                coords = self.bind([center])[0]
            else:
                flags, owner, root = 512, _NONE, _NONE
            out.extend(
                struct.pack(
                    "<8H3fI4f",
                    flags,
                    joint.parent if i else _NONE,
                    owner,
                    root,
                    *coords,
                    *center,
                    joaat("chassis") if i else 0,
                    *quat(joint.world),
                )
            )
        return bytes(out)

    def _header(self, chassis):
        # The vehicle-specific field at +0x14 is still unidentified.
        return struct.pack("<8I", 675, len(chassis.joints), 1, 1, 0, 0, 0, 0)

    def _tables(self, chassis):
        root = struct.pack("<11H", 7, 3, len(self.nodes), 0, len(self.cells), 0, 0, _NONE, 0, _NONE, _NONE)
        return (
            (32, self._markers, len(chassis.joints)),
            (48, root, 1),
            (64, self.nodes.tobytes(), len(self.nodes)),
            (96, self._topology.tobytes(), len(self.cells)),
            (208, self._boxes.tobytes(), len(self.cells)),
        )

    def write(self, v, chassis):
        require(not any(v[160:168]), "Existing deformation data on a new fragment")
        q = alloc(v, _HEADER_SIZE)
        link(v, 160, q)
        v[q : q + 32] = self._header(chassis)
        for off, data, count in self._tables(chassis):
            table(v, q + off, data, count)
        vehicle_damage_bounds.write(v, q, self.nodes, self.cells, chassis)
        vehicle_lattice.write(v, q, self.nodes, self.cells, self.mass)
        vehicle_impacts.write(v, q, self.nodes, self.cells)

    def verify(self, r, chassis):
        q = r.ptr(160)
        require(
            q + _HEADER_SIZE <= r.end
            and r.data[q : q + 32] == self._header(chassis)
            and not any(r.data[q + 112 : q + 128]),
            "Invalid deformation header",
        )
        require(self._pose(chassis) == self._markers, "Changed deformation joint references")
        for off, data, count in self._tables(chassis):
            pos = r.ptr(q + off)
            require(
                r.u(q + off + 8) == count * 65537
                and not r.u(q + off + 12)
                and pos % 16 == 0
                and q + _HEADER_SIZE <= pos
                and pos + len(data) <= r.end
                and r.data[pos : pos + len(data)] == data,
                "Invalid deformation array",
            )
        vehicle_damage_bounds.verify(r, q, self.nodes, self.cells, chassis)
        vehicle_lattice.verify(r, q, self.nodes, self.cells, self.mass)
        vehicle_impacts.verify(r, q, self.nodes, self.cells)

    def describe(self, chassis):
        return dict(
            nodes=len(self.nodes),
            cells=len(self.cells),
            regions=6,
            stages=4,
            bounds_m=self.bounds.tolist(),
            mass=self.mass,
            mapped_boxes=sum(c.kind == 3 and c.bone in {"chassis", "bodyshell"} for c in chassis.shapes),
            mesh_bones=[chassis.joints[i].name for i in sorted(self.body)],
            markers={j.name: j.world[:3, 3].tolist() for j in chassis.joints if j.name in _MARKERS},
        )

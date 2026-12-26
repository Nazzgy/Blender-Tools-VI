"""Render-side tables for an authored body cage and optional passive panels.

The physics and render representations have different row widths. Base owns
both tables. Every drawable refers to the same render layout. The paired
16-bit labels are local identifiers, not a reconstruction of native tooling.
"""

import struct
import zlib

from .geometry import Resource
from .vehicle_writer import alloc, link, require, table


class RenderMap:
    def __init__(self, nodes, cells, markers, regions):
        joint_count = len(markers) // 48
        count = 2 + len(nodes) + len(cells)
        require(count <= 65535, "Too many deformation render rows")
        header = struct.pack(
            "<8I",
            joint_count,
            len(regions),
            len(nodes),
            len(cells),
            2,
            2 + len(nodes),
            0xFFFFFFFF,
            0xFFFFFFFF,
        )
        xyzx = nodes[:, [0, 1, 2, 0]].astype("<f4").tobytes()
        self.rows = header + xyzx + cells.astype("<u2").tobytes()
        self.joints = bytearray()
        for i in range(joint_count):
            flags, parent, owner, root = struct.unpack_from("<4H", markers, 48 * i)
            if flags & 0x200:
                body = first = 65535
            else:
                body = root if root != 65535 else owner
                require(body < len(regions), "Invalid deformation owner")
                if regions[body][0] & 8:
                    body = regions[body][10]
                    require(body < len(regions), "Missing paired deformation region")
                first = regions[body][5]
            self.joints.extend(struct.pack("<4H", body, first, root, parent))
        self.regions = b"".join(
            struct.pack("<4H", (region[0] >> 3) & 1, region[10], region[4], region[5])
            for region in regions
        )
        # A change in rest geometry or bindings invalidates the other tiers.
        self.physics_id = zlib.crc32(markers, zlib.crc32(self.rows)) | 1
        self.layout_id = (zlib.crc32(self.joints, self.physics_id) & 65535) or 1
        self.link_id = (self.layout_id << 16) | (self.physics_id & 65535)

    def _arrays(self):
        return ((16, self.rows, 16), (32, self.joints, 8), (48, self.regions, 8))

    def write(self, v, base):
        draw = Resource(v, len(v)).ptr(24)
        require(
            not any(v[232:240]) and not any(v[draw + 232 : draw + 240]), "Stale deformation map"
        )
        struct.pack_into("<I", v, draw + 200, 1)
        link(v, draw + 232, alloc(v, b"skel\0"))
        struct.pack_into("<HH", v, draw + 256, 1, self.layout_id)
        if base:
            at = alloc(v, 208)
            link(v, 232, at)
            struct.pack_into("<II", v, at, 1001, self.link_id)
            for offset, raw, stride in self._arrays():
                table(v, at + offset, raw, len(raw) // stride)

    def verify(self, r, base):
        draw = r.ptr(24)
        require(draw + 260 <= r.end, "Truncated deformation drawable")
        label = r.ptr(draw + 232)
        require(
            r.u(draw + 200) == 1
            and r.u(draw + 256) == (self.layout_id << 16) | 1
            and label + 5 <= r.end
            and r.data[label : label + 5] == b"skel\0",
            "Invalid drawable deformation link",
        )
        if not base:
            require(not r.u(232, "Q"), "Unexpected secondary deformation map")
            return
        at = r.ptr(232)
        require(
            at % 16 == 0
            and at + 208 <= r.end
            and r.u(at) == 1001
            and r.u(at + 4) == self.link_id
            and not any(r.data[at + 64 : at + 208]),
            "Invalid deformation render map",
        )
        end = at + 208
        for offset, raw, stride in self._arrays():
            pos = r.ptr(at + offset)
            require(
                pos % 16 == 0
                and end <= pos
                and pos + len(raw) <= r.end
                and r.u(at + offset + 8) == (len(raw) // stride) * 65537
                and r.data[pos : pos + len(raw)] == raw,
                "Invalid deformation render table",
            )
            end = pos + len(raw)

"""Encode one CWGV pane payload, excluding the record header and alignment.

Each little-endian uint16 row offset is relative to the end of the offset
table. Runs have inclusive byte coordinates. Omitted exterior pixels are 0,
and a gap between two runs represents a saturated interior (255).
"""

from operator import index

import numpy as np


def _dimensions(width, height):
    try:
        w, h = index(width), index(height)
    except TypeError as exc:
        raise ValueError("Expected integer shatter map dimensions") from exc
    # 255 in the second start position signals a single run.
    if not (1 <= w <= 255 and 1 <= h <= 65535):
        raise ValueError("Invalid shatter map dimensions")
    return w, h


def _row(values):
    active = np.flatnonzero(values)
    if not active.size:
        # Keep an explicit zero instead of inventing an empty-row sentinel.
        return bytes((0, 0, 0, 255))
    lo, hi = int(active[0]), int(active[-1])
    raw = values.tobytes()
    # Split only when it saves space. Keep both runs nonempty, even when
    # every pixel is saturated. A literal FF in either run is just a sample.
    interior = values[lo + 1 : hi] == 255
    ends = np.flatnonzero(np.diff(np.r_[False, interior, False])).reshape(-1, 2)
    if len(ends):
        start, stop = map(int, ends[np.argmax(ends[:, 1] - ends[:, 0])])
        if stop - start > 1:
            a, b = lo + 1 + start, lo + 1 + stop
            return bytes((lo, a - 1)) + raw[lo:a] + bytes((b, hi)) + raw[b : hi + 1]
    return bytes((lo, hi)) + raw[lo : hi + 1] + b"\xff"


def encode(mask: np.ndarray) -> bytes:
    """Return a row directory followed by the unpadded packed samples."""
    if not isinstance(mask, np.ndarray) or mask.ndim != 2 or mask.dtype != np.uint8:
        raise ValueError("Expected a 2D uint8 shatter map")
    _, height = _dimensions(mask.shape[1], mask.shape[0])
    offsets = np.empty(height, dtype="<u2")
    payload = bytearray()
    for y, row in enumerate(mask):
        if len(payload) > 65535:
            raise ValueError("Shatter map row offset exceeds 16 bits")
        offsets[y] = len(payload)
        payload.extend(_row(row))
    return offsets.tobytes() + payload


def decode(payload: bytes, width: int, height: int) -> np.ndarray:
    """Reject malformed spans, duplicate offsets, trailing data and row padding."""
    w, h = _dimensions(width, height)
    if not payload and w == h == 1:
        # Empty 1x1 placeholders have no row directory or samples.
        return np.zeros((1, 1), dtype=np.uint8)
    if len(payload) < 2 * h or len(payload) > h * (2 + w + 3):
        raise ValueError("Invalid shatter map payload length")
    starts = np.frombuffer(payload, dtype="<u2", count=h).astype(int)
    data = memoryview(payload)[2 * h :]
    if starts[0] or np.any(np.diff(starts) <= 0) or starts[-1] >= len(data):
        raise ValueError("Invalid shatter map offsets")
    mask = np.zeros((h, w), dtype=np.uint8)
    for y, begin in enumerate(starts):
        end = starts[y + 1] if y + 1 < h else len(data)
        row = data[begin:end]
        if len(row) < 4:
            raise ValueError("Truncated shatter row")
        lo, hi = row[:2]
        stop = 3 + hi - lo
        if not lo <= hi < w or stop >= len(row):
            raise ValueError("Invalid first shatter span")
        mask[y, lo : hi + 1] = np.frombuffer(row[2:stop], dtype=np.uint8)
        if row[stop] == 255:
            if stop + 1 != len(row):
                raise ValueError("Trailing bytes after shatter row")
            continue
        if stop + 2 >= len(row):
            raise ValueError("Truncated second shatter span")
        left, right = row[stop : stop + 2]
        if not hi + 1 < left <= right < w or len(row) != stop + 3 + right - left:
            raise ValueError("Invalid second shatter span")
        mask[y, hi + 1 : left] = 255
        mask[y, left : right + 1] = np.frombuffer(row[stop + 2 :], dtype=np.uint8)
    return mask


def _edge_depth(inside):
    """Truncated Euclidean distance from pixel centres to the pane exterior.

    Evaluate the separable minimum of dx² + dy² on a 3x coverage grid.
    The half-sample correction places a straight edge between the last
    covered sample and its nearest uncovered neighbour.
    """
    reach = 15
    padded = np.pad(inside, reach)
    h, w = inside.shape
    # Only output columns need horizontal distances, but retain all rows
    # until the second pass so slopes and cutouts keep their shape.
    horizontal = np.full((h + 2 * reach, w // 3), reach**2, dtype=np.int16)
    for dx in range(-reach, reach + 1):
        col = reach + 1 + dx
        np.minimum(horizontal, dx * dx, out=horizontal, where=~padded[:, col : col + w : 3])
    squared = np.full((h // 3, w // 3), reach**2, dtype=np.int16)
    for dy in range(-reach, reach + 1):
        row = reach + 1 + dy
        np.minimum(squared, horizontal[row : row + h : 3] + dy * dy, out=squared)
    return np.maximum(0, (np.sqrt(squared.astype(float)) - 0.5) / 3)


def mask_from_triangles(projected: np.ndarray, width: int, height: int) -> np.ndarray:
    """Rasterize the silhouette union at (x+.5, y+.5) in pixel-edge space.

    The 54 units/pixel ramp approximates observed pane borders. It is an
    authoring choice, independent of the row codec and game impact tuning.
    """
    w, h = _dimensions(width, height)
    if w * h > 65535:
        raise ValueError("Projected shatter map too large")
    tri = np.asarray(projected, dtype=float)
    if tri.ndim != 3 or tri.shape[1:] != (3, 2) or not len(tri) or not np.isfinite(tri).all():
        raise ValueError("Expected finite projected triangles of shape (n, 3, 2)")
    x = (np.arange(3 * w) + 0.5) / 3
    y = (np.arange(3 * h) + 0.5) / 3
    covered = np.zeros((len(y), len(x)), dtype=bool)
    low = tri.min(axis=1)
    high = tri.max(axis=1)
    for points, (x0, y0), (x1, y1) in zip(tri, low, high, strict=True):
        ax, ay = points[1] - points[0]
        bx, by = points[2] - points[0]
        area = ax * by - ay * bx
        if abs(area) < 1.0e-12:
            continue
        cols = slice(x.searchsorted(x0), x.searchsorted(x1, side="right"))
        rows = slice(y.searchsorted(y0), y.searchsorted(y1, side="right"))
        dx = x[None, cols] - points[0, 0]
        dy = y[rows, None] - points[0, 1]
        a = (dx * by - dy * bx) / area
        b = (dy * ax - dx * ay) / area
        covered[rows, cols] |= (a >= -1.0e-9) & (b >= -1.0e-9) & (a + b <= 1 + 1.0e-9)
    if not covered[1::3, 1::3].any():
        raise ValueError("Projected pane covers no pixel centres")
    return np.rint(np.minimum(255.0, _edge_depth(covered) * 54.0)).astype(np.uint8)

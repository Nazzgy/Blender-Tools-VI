"""Opaque BC1 vehicle texture payloads. Does not write any archives or game files."""
import numpy as np

from . import textures


def _bc1(image):
    """Select endpoints along the luminance axis and fit the four RGB565 colours."""
    h, w, _ = image.shape
    blocks = image[:, :, :3].reshape(h//4, 4, w//4, 4, 3).transpose(0, 2, 1, 3, 4)
    rgb = blocks.reshape(-1, 16, 3).astype(np.int32)
    light = rgb @ np.array([3, 5, 2])
    row = np.arange(len(rgb))

    def pack(index):
        c = (rgb[row, index] * [31, 63, 31] + 127) // 255
        return c[:, 0]*2048 + c[:, 1]*32 + c[:, 2]

    def expand(word):
        channels = np.stack([word >> 11, (word >> 5) & 63, word & 31], 1)
        return (channels*255 + [15, 31, 15]) // [31, 63, 31]

    a, b = pack(light.argmax(1)), pack(light.argmin(1))
    # Enforce four-colour mode, including fully black or constant blocks.
    a, b = np.maximum(np.maximum(a, b), 1), np.minimum(a, b)
    b = np.minimum(b, a-1)
    x, y = expand(a), expand(b)
    palette = np.stack([x, y, (2*x+y)//3, (x+2*y)//3], 1).astype(np.int32)
    indices = np.zeros(rgb.shape[:2], dtype=np.uint32)
    best = np.full_like(indices, 1 << 30)
    for j in range(4):
        distance = np.sum((rgb - palette[:, j, None, :])**2, axis=2)
        indices[distance < best] = j
        best = np.minimum(best, distance)
    bits = (indices << np.arange(0, 32, 2, dtype=np.uint32)).sum(1, dtype=np.uint32)
    words = np.column_stack((a, b, bits & 65535, bits >> 16))
    return words.astype("<u2").view("B").reshape(h//4, w//4, 8)


def encode_mips(image, mode, mips, non_tail):
    """Pack top-down RGB or opaque RGBA bytes using the reader's measured layout."""
    if image.ndim != 3 or image.dtype != np.uint8 or image.shape[2] not in (3, 4):
        raise ValueError("Expected RGB or RGBA bytes")
    if image.shape[2] == 4 and np.any(image[:, :, 3] != 255):
        raise ValueError("An opaque texture is required")
    h, w = image.shape[:2]
    if mode not in (0, 1, 2, 3) or min(w,h) < 1 or max(w,h) > 4096 or w & (w-1) or h & (h-1):
        raise ValueError("Expected power-of-two dimensions up to 4096 and a 2D tile mode")
    if not 0 <= non_tail <= mips:
        raise ValueError("Invalid mip tail")
    levels, size = textures.layout(w, h, 72, mode, mips, non_tail)
    order = textures.tile(8, mode)
    th, tw = order.shape
    raw = bytearray(size)
    image = image[:, :, :3]
    for level, (w,h,x,y,unit,ox,oy,length,start) in enumerate(levels):
        if level:
            sy, sx = image.shape[0]//h, image.shape[1]//w
            count = sx * sy
            sums = image.reshape(h, sy, w, sx, 3).sum((1, 3), dtype=np.uint16)
            image = ((sums + count//2)//count).astype(np.uint8)
        padded = np.pad(image, ((0, y*4-h), (0, x*4-w), (0, 0)), mode="edge")
        yy, xx = np.indices((y, x))
        yy += oy
        xx += ox
        address = ((yy//th)*((x+tw-1)//tw) + xx//tw)*th*tw + order[yy%th, xx%tw]
        target = np.frombuffer(raw, np.uint8, count=length, offset=start).reshape(-1, unit)
        target[address] = _bc1(padded)
    return bytes(raw)

"""Opaque BC1 vehicle texture payloads. Does not write any archives or game files."""
import struct
import zlib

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


def append_bc1(data, template_key, new_key, image):
    """Return a separate RDS5 image using the template's tile and chunk geometry.

    Only append to a sorted ETPF v634 dictionary with space in both indices.
    The auxiliary eight-byte field is copied verbatim from the template.
    """
    return _write_bc1(data, None, data, template_key, new_key, image)


def rebind_bc1(data, target_key, template, template_key, image):
    """Redirect one existing key in a private copy. All consumers of that key see the change.

    The template can be a read-only memory map of a different RDS5 pool.
    No original chunks or other dictionary records are replaced.
    """
    return _write_bc1(data, target_key, template, template_key, None, image)


def _directory(data, grow=False):
    if len(data) < 48 or len(data) % 256 or data[:4] != b"RDS5":
        raise ValueError("Invalid RDS5 header")
    count = struct.unpack_from("<I", data, 4)[0]
    if count < 3 or 16 + 8*count > len(data):
        raise ValueError("Invalid chunk count")
    words = np.frombuffer(data, "<u8", count=count, offset=16)
    pages = (words[1:] >> 30) & 0x3fffff
    header, first = [(int(word) & 0xffffff)*256 for word in words[:2]]
    base = int(pages[-1])
    if not 16 + 8*count <= header < header+16 <= first < len(data):
        raise ValueError("Invalid directory offsets")
    if (int(words[-1]) & 0xffffff)*256 != len(data) or int.from_bytes(data[8:14], "little") != base*4096:
        raise ValueError("Unexpected end of texture storage")
    magic, version, n, extra = struct.unpack_from("<4sIII", data, header)
    rows = header + 16
    hashes, aux, tail = rows + 16*n, rows + 24*n, rows + 32*n
    end = tail + extra
    if magic != b"ETPF" or version != 634 or n == 0 or end > first:
        raise ValueError("Invalid texture dictionary")
    if grow and (end+32 > first or any(data[end:end+32])):
        raise ValueError("Unsupported or full texture dictionary")
    keys = np.frombuffer(data, "<u8", count=n, offset=hashes)
    if np.any(keys[1:] <= keys[:-1]) or np.any(pages[1:] <= pages[:-1]):
        raise ValueError("Unsorted texture dictionary or page index")
    return count, pages, header, keys, end


def _write_bc1(data, target_key, template, template_key, new_key, image):
    count, target_pages, header, keys, end = _directory(data, grow=new_key is not None)
    base = int(target_pages[-1])
    n = len(keys)
    rows = header + 16
    hashes, aux, tail = rows + 16*n, rows + 24*n, rows + 32*n
    if new_key is not None and not int(keys[-1]) < new_key < 1 << 64:
        raise ValueError("A new key above all current keys is required")
    if new_key is None:
        matches = np.flatnonzero(keys == target_key)
        if len(matches) != 1:
            raise ValueError("Missing target key")
        target_offset = rows + 16*int(matches[0])
    _, pages, template_header, template_keys, _ = _directory(template)
    found = np.flatnonzero(template_keys == template_key)
    if len(found) != 1:
        raise ValueError("Unknown template")
    i = int(found[0])
    a,b,c,d = struct.unpack_from("<4I", template, template_header + 16 + i*16)
    w, h = (a & 16383)+1, ((a >> 14) & 16383)+1
    if image.shape[:2] != (h,w) or (b >> 3 & 127) != 72 or (b >> 10 & 2047) or (b >> 21 & 3) == 3:
        raise ValueError("Expected a matching two-dimensional sRGB BC1 template")
    raw = encode_mips(image, b >> 24 & 15, max(1, (a >> 28)+(b & 7)), b & 7)
    start = c & 0x1fffff
    stop = start + len(raw)//4096
    lo, hi = map(int, pages.searchsorted([start, stop]))
    if hi >= len(pages) or pages[lo] != start or pages[hi] != stop or np.any(pages[1:] <= pages[:-1]):
        raise ValueError("Template must span complete chunks")
    extra_words = hi-lo
    index_end = 16 + 8*count
    if (base + stop-start >= 1 << 21 or index_end+8*extra_words > header
            or any(data[index_end:index_end+8*extra_words])):
        raise ValueError("No room for new chunk offsets")
    out = bytearray(data)
    new_row = struct.pack("<4I", a, b, (c & ~0x1fffff) | base, d)
    if new_key is None:
        out[target_offset:target_offset+16] = new_row
    else:
        out[rows:end+32] = (data[rows:hashes] + new_row + data[hashes:aux] + struct.pack("<Q", new_key)
                            + data[aux:tail] + data[aux+i*8:aux+i*8+8] + data[tail:end])
        struct.pack_into("<I", out, header+8, n+1)
    struct.pack_into("<I", out, 4, count+extra_words)
    out[8:14] = (base*4096+len(raw)).to_bytes(6, "little")
    for j in range(lo, hi+1):
        address = len(out)//256
        if address >= 1 << 24:
            raise ValueError("Texture data exceeds address space")
        page = int(pages[j])-start
        padding = 0
        if j < hi:
            length = (int(pages[j+1])-int(pages[j]))*4096
            if length > 16 << 20:
                raise ValueError("Oversized chunk")
            packed = zlib.compress(raw[page*4096:page*4096+length], 9)
            padding = -len(packed) % 256
            out.extend(packed)
            out.extend(bytes(padding))
        value = (padding << 52) | ((base+page) << 30) | (8 << 26) | address
        struct.pack_into("<Q", out, index_end-8+8*(j-lo), value)
    return bytes(out)

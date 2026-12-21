"""OpenRage text names and a disposable, content-checked index of their byte offsets."""
from array import array
from bisect import bisect_left
import hashlib
import io
from pathlib import Path
import re
import sys
import tempfile

from . import archive


MAX_BYTES = 128 << 20
MAX_NAMES = 4_000_000
MAX_LINE = 1024
# Native-width array views are local to this machine. Bump when parsing or hashing changes.
MAGIC = b"BTVI-names-1:" + sys.byteorder.encode()
HEADER = len(MAGIC) + 32
UNSAFE = re.compile(r'[\\:*?"<>|\x00-\x1f]|\.rpf/|^[0-9a-f]{16}$')


def _name(line):
    if len(line) > MAX_LINE:
        return None
    word = line.strip().decode("utf-8").lower()
    if not word or word.startswith("//") or UNSAFE.search(word):
        return None
    # A slash may be part of a name, but never let a label add a mount or traverse a path.
    if any(part in ("", ".", "..") for part in word.split("/")):
        return None
    return word


def _at(data, offset):
    end = data.find(b"\n", offset, offset + MAX_LINE + 1)
    if end == -1:
        end = len(data)
    if not 0 <= offset < end <= offset + MAX_LINE:
        return None
    return _name(data[offset:end])


def _build(data):
    offsets = {}
    pos = 0
    for line in io.BytesIO(data):
        word = _name(line.removesuffix(b"\n"))
        if word:
            key = archive.name64(word)
            previous = offsets.setdefault(key, pos)
            if previous is not None and previous != pos and _at(data, previous) != word:
                offsets[key] = None  # Two different names for one key are ambiguous.
            if len(offsets) > MAX_NAMES:
                raise ValueError("Too many names")
        pos += len(line)
    keys = sorted(k for k, off in offsets.items() if off is not None)
    if not keys:
        raise ValueError("No usable names")
    return array("Q", keys).tobytes() + array("I", (offsets[k] for k in keys)).tobytes()


class Index:
    """Keep the text and two packed arrays, not a million Python strings and dict entries."""
    def __init__(self, data, body, status):
        self.data = data
        view = memoryview(body)
        split = len(body) // 12 * 8
        self.keys = view[:split].cast("Q")
        self.offsets = view[split:].cast("I")
        self.status = status

    def __len__(self):
        return len(self.keys)

    def get(self, key):
        i = bisect_left(self.keys, key)
        if i < len(self.keys) and self.keys[i] == key:
            return _at(self.data, self.offsets[i])
        return None


def _header(data, body):
    digest = hashlib.sha256(data)
    digest.update(body)
    return MAGIC + digest.digest()


def _save(path, data, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        temp = Path(out.name)
        try:
            out.write(_header(data, body))
            out.write(body)
            out.close()
            temp.replace(path)
        finally:
            if not out.closed:
                out.close()
            temp.unlink(missing_ok=True)


def load(source, cache):
    with source.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Vocabulary exceeds 128 MiB")
    data = data.removeprefix(b"\xef\xbb\xbf")
    if cache is not None:
        try:
            with cache.open("rb") as stream:
                header = stream.read(HEADER)
                body = stream.read(12 * MAX_NAMES + 1)
            if body and len(body) % 12 == 0 and header == _header(data, body):
                return Index(data, body, "cached")
        except OSError:
            pass
    body = _build(data)
    if cache is not None:
        try:
            _save(cache, data, body)
            return Index(data, body, "cache built")
        except OSError:
            pass
    return Index(data, body, "memory only")

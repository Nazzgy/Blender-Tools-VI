"""Direct RDS5 texture access. Tile layouts follow GFX10 S4K and D64K."""
import struct
import zlib
from functools import lru_cache

import numpy as np

from . import blocks, bcpack

# Swizzle patterns and snapshot layout adapted from gta6x (MIT, HolyRoses).
# See bcpack/notices.py. D64K R8 swaps the two least significant Y bits.
S4K = {1:"xxxxyyyyyxyx",2:"xxxyyyxyxyx",4:"xxyyyxyxyx",8:"xyyxxyxyx",16:"yyxxyxyx"}
D64K = {1:"xxxyyyxyyxyxyxyx",2:"xxxyyyxyxyxyxyx",4:"xxyyyxyxyxyxyx",
        8:"xyxxyyxyxyxyx",16:"xyxyyxyxyxyx"}
PLAIN = {10:8,11:8,28:4,29:4,54:2,61:1,65:1,87:4,91:4}
BC = {71:8,72:8,74:16,75:16,77:16,78:16,80:8,83:16,95:16,96:16,98:16,99:16}


@lru_cache(maxsize=10)
def tile(size, mode):
    pattern = (S4K if mode else D64K)[size]
    tw,th = 1<<pattern.count("x"),1<<pattern.count("y")
    y,x = np.indices((th,tw))
    if not mode and size==1:
        y = (y & ~3) | ((y&1)<<1) | ((y&2)>>1)
    order = np.zeros_like(x)
    for i,axis in enumerate(pattern):
        coord = x if axis=="x" else y
        order |= ((coord>>pattern[:i].count(axis))&1)<<i
    return order


@lru_cache(maxsize=2048)
def layout(width,height,fmt,mode,mips,non_tail):
    unit = BC.get(fmt) or PLAIN.get(fmt)
    if not unit or not 1<=mips<=max(width,height).bit_length() or non_tail>mips:
        raise ValueError("Invalid texture layout")
    block = 4 if fmt in BC else 1
    th,tw = tile(unit,mode).shape
    capacity = 8 if mode else 12
    size = tw*th*unit
    levels = []
    tail = None
    for i in range(mips):
        w,h = max(1,width>>i),max(1,height>>i)
        x,y = (w+block-1)//block,(h+block-1)//block
        if mips>1 and tail is None and i>=non_tail and x<=tw//2 and y<=th and mips-i<=capacity:
            tail = i
        ox = oy = 0
        if tail is not None:
            slot = capacity-1-i+tail
            micro = slot if slot<=6 else 1<<(slot-4)
            mx = sum(((micro>>(2*j+1))&1)<<j for j in range(5))
            my = sum(((micro>>(2*j))&1)<<j for j in range(5))
            mw = 1<<(S4K[unit][:8-(unit.bit_length()-1)].count("x"))
            ox,oy = mx*mw,my*(256//unit//mw)
            if ox+x>tw or oy+y>th:
                raise ValueError("Invalid mip tail")
            length = size
        else:
            length = ((x+tw-1)//tw)*((y+th-1)//th)*size
        levels.append((w,h,x,y,unit,ox,oy,length))
    offset = size if tail is not None else 0
    for i in reversed(range(mips)):
        if tail is not None and i>=tail:
            levels[i] += (0,)
        else:
            levels[i] += (offset,)
            offset += levels[i][-2]
    return levels,offset


def untile(raw, x, y, size, mode, ox, oy):
    order = tile(size,mode)
    th,tw = order.shape
    bw,bh = (x+tw-1)//tw,(y+th-1)//th
    tiled = np.frombuffer(raw,np.uint8).reshape(bh,bw,tw*th,size)
    linear = tiled[:,:,order,:].transpose(0,2,1,3,4).reshape(bh*th,bw*tw,size)
    return linear[oy:oy+y,ox:ox+x].copy()


def plain(data,fmt):
    if fmt in (28,29):
        return data
    if fmt in (87,91):
        return data[:,:,[2,1,0,3]]
    if fmt in (10,11,54):
        values = data.view("<u2" if fmt==11 else "<f2").astype(np.float32)
        if fmt==11:
            values /= 65535
        if fmt==54:
            values = np.repeat(values,4,axis=2)
            values[:,:,3] = 1
        return np.nan_to_num(values)
    result = np.full((*data.shape[:2],4),255,dtype=np.uint8)
    if fmt==65:
        result[:,:,3] = data[:,:,0]
    else:
        result[:,:,:3] = data
    return result


def volume(raw,width,height,depth,unit,z):
    pattern = {2:"xxzyzxyzxyz",8:"xzyxzyxzy"}[unit]
    tw,th,td = (1<<pattern.count(c) for c in "xyz")
    y,x = np.indices((height,width))
    offset = np.zeros_like(x)
    for bit,c in enumerate(pattern):
        coord = {"x":x,"y":y,"z":z}[c]
        offset |= ((coord>>pattern[:bit].count(c))&1)<<bit
    index = ((z//td*((height+th-1)//th) + y//th)*((width+tw-1)//tw) + x//tw)
    return np.frombuffer(raw,np.uint8).reshape(-1,unit)[index*(4096//unit)+offset]


class Store:
    def __init__(self, path):
        self.path = path
        with path.open("rb") as f:
            if f.read(4) != b"RDS5":
                raise ValueError("Unknown TTPF")
            n = struct.unpack("<I",f.read(4))[0]
            if not 2 <= n <= 4000000:
                raise ValueError("Invalid page index")
            f.seek(16)
            words = np.frombuffer(f.read(n*8),"<u8")
            self.words = words[1:]
            self.pages = (self.words>>30)&0x3fffff
            f.seek((int(words[0])&0xffffff)*256)
            magic,_,count,_ = struct.unpack("<4sIII",f.read(16))
            if magic!=b"ETPF" or count>1000000:
                raise ValueError("Invalid texture dictionary")
            self.rows = np.frombuffer(f.read(count*16),"<u4").reshape(count,4)
            self.hashes = np.frombuffer(f.read(count*8),"<u8")
            self.starts = np.sort(self.rows[:,2]&0x1fffff)

    def chunk(self, i):
        word, following = int(self.words[i]),int(self.words[i+1])
        codec = word>>26 & 15
        offset = (word&0xffffff)*256
        length = (following&0xffffff)*256-offset-(word>>52)
        if not 0 < length <= 16<<20:
            raise ValueError('Invalid texture chunk extent')
        with self.path.open("rb") as f:
            f.seek(offset)
            data = f.read(length)
        expected = (int(self.pages[i+1])-int(self.pages[i]))*4096
        if not 0 < expected <= 16<<20 or len(data)!=length:
            raise ValueError("Invalid texture page size")
        if codec in bcpack.WIDTHS:
            return bcpack.decompress(data,codec,expected)
        if codec not in (0,8):
            raise ValueError(f"Unknown texture codec {codec}")
        if codec==8:
            decoder = zlib.decompressobj()
            data = decoder.decompress(data,expected+1)
            if not decoder.eof:
                return None
        if len(data)!=expected:
            raise ValueError("Incomplete texture page")
        return data

    def span(self, offset, length, cache):
        if not 0<length<=128<<20:
            raise ValueError("Invalid texture allocation size")
        parts = []
        i = int(self.pages.searchsorted(offset//4096,"right"))-1
        while length:
            if not 0<=i<len(self.words)-1:
                raise ValueError("Missing texture page")
            inside = offset-int(self.pages[i])*4096
            count = min(length,int(self.pages[i+1])*4096-offset)
            if inside<0 or count<=0:
                raise ValueError("Invalid page boundaries")
            if i not in cache:
                cache.clear()
                cache[i] = self.chunk(i)
            parts.append(cache[i][inside:inside+count])
            length -= count
            offset += count
            i += 1
        return b"".join(parts)

    def pixels(self, key, mip=0, layer=None):
        i = int(self.hashes.searchsorted(np.uint64(key)))
        if i >= len(self.hashes) or int(self.hashes[i]) != key:
            return None
        a,b,c,_ = map(int,self.rows[i])
        width,height = (a&16383)+1, (a>>14&16383)+1
        fmt,mode,depth = b>>3&127,b>>24&15,(b>>10&2047)+1
        start = c&0x1fffff
        j = self.starts.searchsorted(start,"right")
        end = int(self.starts[j]) if j<len(self.starts) else int(self.pages[-1])
        mips = max(1,(a>>28)+(b&7))
        if not 0<=mip<mips or (layer is not None and not 0<=layer<depth):
            raise ValueError("Invalid mip or slice")
        selected = range(depth) if layer is None else (layer,)
        cache = {}
        if b>>21&3 == 3:
            if mode!=1 or mips!=1 or fmt not in (10,54):
                raise ValueError("Unsupported volume")
            raw = self.span(start*4096,(end-start)*4096,cache)
            results = [plain(volume(raw,width,height,depth,PLAIN[fmt],z),fmt) for z in selected]
            return results if depth>1 and layer is None else results[0]
        cube = mode in (9,10,11,12)
        if mode>3 and not cube:
            raise ValueError("Unsupported tile mode")
        if cube:
            idx = int(self.pages.searchsorted(start))+mode-9
            start = int(self.pages[idx])
            mode = 1
        levels,stride = layout(width,height,fmt,mode,mips,b&7)
        w,h,x,y,unit,ox,oy,length,offset = levels[mip]
        if stride*depth>(end-start)*4096 or w*h*len(selected)>33554432:
            raise ValueError("Invalid or oversized texture")
        results = []
        for z in selected:
            at = offset+stride*z if cube else offset*depth+length*z
            raw = self.span(start*4096+at,length,cache)
            tiled = untile(raw,x,y,unit,mode,ox,oy)
            if fmt in BC:
                decoded = blocks.decode(tiled.reshape(-1,unit),fmt)
                pixels = decoded.reshape(y,x,4,4,4).transpose(0,2,1,3,4).reshape(y*4,x*4,4)[:h,:w]
            else:
                pixels = plain(tiled,fmt)
            results.append(pixels)
        return results if depth>1 and layer is None else results[0]


class Textures:
    def __init__(self, lib):
        self.aliases = {}
        self.stores = []
        self.images = {}
        self.missing = set()
        self.resolved = {}
        try:
            raw,_ = lib.read("textures.rpf","ttdb/globalduplicates.ztdup","")
            if raw[:4]==b"EDUP":
                count = struct.unpack_from("<I",raw,4)[0]
                self.aliases.update(struct.iter_unpack("<QQ",raw[8:8+16*count]))
        except (KeyError,ValueError,OSError,struct.error):
            pass
        paths = list(lib.root.glob("data/ttdb/**/*.ttpf"))
        paths.extend(lib.root.glob("pack/*/data/ttdb/**/*.ttpf"))
        for path in sorted(paths,key=lambda p:"vehicle" not in p.name):
            try:
                self.stores.append(Store(path))
            except (ValueError,OSError,struct.error):
                continue

    def contains(self,key):
        key = self.aliases.get(key,key)
        if key not in self.resolved:
            self.resolved[key] = False
            for store in self.stores:
                i = int(store.hashes.searchsorted(np.uint64(key)))
                if i < len(store.hashes) and int(store.hashes[i]) == key:
                    self.resolved[key] = True
                    break
        return self.resolved[key]

    def pixels(self,key):
        key = self.aliases.get(key,key)
        if key and key not in self.missing:
            for store in self.stores:
                try:
                    pixels = store.pixels(key)
                    if pixels is not None:
                        return pixels
                except (ValueError,TypeError,IndexError,zlib.error,OSError):
                    continue
            self.missing.add(key)

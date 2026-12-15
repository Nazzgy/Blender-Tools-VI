"""Read the top mip from local RDS5 stores. No disk cache or image conversion tools."""
from pathlib import Path
import struct
import zlib

import numpy as np

from . import blocks


def untile(raw, width, height, size, mode, tail=False):
    patterns = {4:"xxyyyxyxyx", 8:"xyyxxyxyx",16:"yyxxyxyx"} if mode else {
        4:"xxyyyxyxyxyxyx",8:"xyxxyyxyxyxyx",16:"xyxyyxyxyxyx"}
    pattern = patterns[size]
    tw, th = 1 << pattern.count("x"), 1 << pattern.count("y")
    bw, bh = (width+tw-1)//tw, (height+th-1)//th
    count = bw*bh*tw*th
    if count*size>len(raw):
        raise ValueError("Incomplete tiled texture")
    coords = np.arange(tw*th)
    coords = coords.reshape(th,tw)
    order = np.zeros_like(coords)
    shifts = {"x":0,"y":0}
    for i,axis in enumerate(pattern):
        values = coords%tw if axis=="x" else coords//tw
        order |= ((values>>shifts[axis])&1)<<i
        shifts[axis]+=1
    tiled = np.frombuffer(raw[-count*size:],np.uint8).reshape(bh,bw,tw*th,size)
    linear = tiled[:,:,order,:].transpose(0,2,1,3,4).reshape(bh*th,bw*tw,size)
    start = tw//2 if tail else 0
    return linear[:height,start:start+width].copy()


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
        if codec not in (0,8) or not 0 < length <= 16<<20:
            return None
        with self.path.open("rb") as f:
            f.seek(offset)
            data = f.read(length)
        if codec==8:
            decoder = zlib.decompressobj()
            data = decoder.decompress(data,16<<20)
            if not decoder.eof:
                return None
        return data

    def pixels(self, key):
        i = int(self.hashes.searchsorted(np.uint64(key)))
        if i >= len(self.hashes) or int(self.hashes[i]) != key:
            return None
        a,b,c,_ = map(int,self.rows[i])
        width,height = (a&16383)+1, (a>>14&16383)+1
        fmt,mode,depth = b>>3&127,b>>24&15,(b>>10&2047)+1
        start = c&0x1fffff
        j = self.starts.searchsorted(start,"right")
        end = int(self.starts[j]) if j<len(self.starts) else int(self.pages[-1])
        if width*height>16777216 or mode>3:
            return None
        first = int(self.pages.searchsorted(start))
        last = int(self.pages.searchsorted(end))-1
        if first>last or last>=len(self.words)-1:
            return None
        if fmt in (28,29) and depth==8 and width==128 and height==256:
            return [untile(self.chunk(k),width,height,4,mode) for k in range(first,last+1)]
        if depth!=1 or fmt not in (71,72,83,98,99):
            return None
        raw = self.chunk(last)
        if raw is None:
            return None
        x,y = (width+3)//4,(height+3)//4
        size = 8 if fmt in (71,72) else 16
        tw,th = ((32,16) if size==8 else (16,16)) if mode else ((128,64) if size==8 else (64,64))
        tail = x<=tw//2 and y<=th and (a>>28)+(b&7)>1
        if tail:
            raw = raw[:tw*th*size]
        tiled = untile(raw,x,y,size,mode,tail)
        pixels = blocks.decode(tiled.reshape(-1,size),fmt)
        return pixels.reshape(y,x,4,4,4).transpose(0,2,1,3,4).reshape(y*4,x*4,4)[:height,:width]


class Textures:
    def __init__(self, lib):
        self.aliases = {}
        self.stores = []
        self.images = {}
        self.missing = set()
        try:
            raw,_ = lib.read("textures.rpf","ttdb/globalduplicates.ztdup","")
            if raw[:4]==b"EDUP":
                count = struct.unpack_from("<I",raw,4)[0]
                self.aliases.update(struct.iter_unpack("<QQ",raw[8:8+16*count]))
        except (KeyError,ValueError,OSError,struct.error):
            pass
        for path in sorted(lib.root.glob("data/ttdb/**/*.ttpf"),key=lambda p:"vehicle" not in p.name):
            try:
                self.stores.append(Store(path))
            except (ValueError,OSError,struct.error):
                continue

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

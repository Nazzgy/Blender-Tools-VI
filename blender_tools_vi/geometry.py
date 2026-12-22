"""Decode render geometry directly from RAGE resource pages."""
import struct
import numpy as np


class Resource:
    def __init__(self, data, virtual):
        self.data = data
        self.end = virtual

    def u(self, pos, fmt="I"):
        return struct.unpack_from("<"+fmt, self.data, pos)[0]

    def ptr(self, pos, physical=False):
        a = self.u(pos, "Q") - (0x60000000 if physical else 0x50000000)
        if not 0 <= a < (len(self.data)-self.end if physical else self.end):
            raise ValueError("Invalid resource pointer")
        return a + (self.end if physical else 0)

    def pointers(self, pos, count):
        start = self.ptr(pos)
        if not 0 < count <= 4096 or start + count*8 > self.end:
            raise ValueError("Invalid pointer list")
        return [self.ptr(start+i*8) for i in range(count)]

    def drawables(self):
        for off in range(0, self.end-96, 16):
            if self.data[off+83] != 80 or self.u(off,"Q") or self.u(off+16,"Q") >> 24 not in (0,80):
                continue
            try:
                model = self.ptr(off+80)
                first = self.pointers(model, self.u(model+8,"H"))[0]
                g = self.ptr(self.ptr(first+8))
                self.ptr(self.ptr(g+8)+24, True)
                self.ptr(self.ptr(self.ptr(g+64))+24, True)
            except (ValueError, struct.error):
                continue
            yield off

    def skeleton(self, off):
        if not self.u(off+24,"Q"):
            return []
        s = self.ptr(off+24)
        count = self.u(s+108,"H")
        if count > 4096:
            raise ValueError("Invalid skeleton")
        start = self.ptr(s+40)
        result = []
        for i in range(count):
            b = start + i*80
            name = self.ptr(b+48)
            label = self.data[name:name+120].split(b"\0")[0].decode("utf8","replace")
            result.append((label, self.u(b+70,"h"),struct.unpack_from("<3f",self.data,b+16),
                           struct.unpack_from("<4f",self.data,b),struct.unpack_from("<3f",self.data,b+32)))
        return result

    def shaders(self, off):
        if not self.u(off+16,"Q"):
            return []
        group = self.ptr(off+16)
        out = []
        for shader in self.pointers(group+16, self.u(group+24,"H")):
            maps = {}
            if self.u(shader+16,"Q") and self.u(shader+32,"Q"):
                tex = self.ptr(shader+16)
                params = self.ptr(shader+32)
                for i in range(self.data[params+1]):
                    key, value = struct.unpack_from("<II",self.data,params+8+8*i)
                    at = tex + 8*(value//4)
                    if at+8 > self.end or not self.u(at,"Q"):
                        continue
                    ref = self.ptr(at)
                    if self.u(ref+48,"Q"):
                        h = self.u(self.ptr(ref+48)+8,"Q")
                        if h and h != 0x5D7A3A87CC19967D:
                            maps[key] = h
            out.append((self.u(shader),maps))
        return out

    def array(self, pos, dtype, n):
        if n > 16000000:
            raise ValueError("Excessive geometry buffer")
        return np.frombuffer(self.data,dtype,count=n,offset=pos)

    def faces(self,g):
        buffer = self.ptr(self.ptr(g+64))
        address = self.ptr(buffer+24,True)
        count, _, triangles, refs = struct.unpack_from("<HHII",self.data,address)
        offsets = self.array(address+12,"<u2",count*8).reshape(-1,8)[:,2:4].astype(np.int64)
        offsets[1:] += np.cumsum(np.diff(offsets,axis=0)<0,axis=0)*65536
        spans = np.diff(np.vstack((offsets,[refs,triangles])),axis=0)
        if not count or offsets[0].any() or spans.min()<0 or triangles>4000000:
            raise ValueError("Invalid meshlet spans")
        start = address+12+count*16
        words = self.array(start,"<u4",triangles)
        local = (words[:,None] >> np.array([0,7,14],dtype=np.uint32)) & 127
        if np.any(local.max(axis=1) >= np.repeat(spans[:,0],spans[:,1])):
            raise ValueError("Invalid meshlet triangle")
        idx = local + np.repeat(offsets[:,0],spans[:,1])[:,None]
        size = self.u(buffer+8)*(self.u(buffer+12,"H")&4095)
        wide = size and start+4*triangles+2*refs > address+size
        return self.array(start+4*triangles,"<u4" if wide else "<u2",refs)[idx].astype(np.int32)

    def mesh(self, g):
        faces = self.faces(g)
        n = int(faces.max())+1
        vb = self.ptr(g+8)
        data = self.ptr(vb+24,True)
        desc = self.ptr(vb+64)

        def channel(i):
            width = self.data[desc+208+i]
            return data+self.u(desc+4*i),width,self.data[desc+260+i]

        addr,width,fmt = channel(0)
        if width == 12:
            xyz = self.array(addr,"<f4",n*3).reshape(n,3).copy()
        elif width == 8:
            w = self.array(addr,"<u8",n)
            a,b,c = (w>>8)&0xffffff, ((w>>24)&0xffff00)|(w&255), w>>48
            axes = self.u(data+108)
            values = np.column_stack((a,b,c)).astype(np.float32)
            scaled = values*self.array(data+112,"<f4",3)
            xyz = (scaled + self.array(data+96,"<f4",3))[:, ((2,1,0),(1,2,0),(0,1,2))[axes]]
        else:
            raise ValueError("Unsupported position format")
        if not np.all(np.isfinite(xyz)):
            raise ValueError("Invalid vertex positions")
        channels = {}
        for slot in (4,16,17,20,21,24,25,26,28,29,30,31):
            at,w,t = channel(slot)
            if not w:
                continue
            if slot >= 28:
                uv = self.array(at,"<i2" if w==4 else "<f4",2*n).reshape(n,2).astype(np.float32)
                if w == 4:
                    uv /= 8192
                uv[:,1] = 1-uv[:,1]
                channels[slot] = uv
            elif slot == 4:
                if w == 12:
                    normal = self.array(at,"<f4",3*n).reshape(n,3).copy()
                else:
                    raw = self.array(at,"<u4",n)
                    bits = np.where((raw>>31!=0)|(t==24),10,8)
                    mask = (1<<bits)-1
                    x,y = [(v&mask)*2/mask-1 for v in (raw,raw>>bits)]
                    if t == 24:
                        z = ((raw>>20)&1023)*2/1023-1
                    else:
                        z = 1-abs(x)-abs(y)
                        x += np.sign(x)*np.minimum(z,0)
                        y += np.sign(y)*np.minimum(z,0)
                    normal = np.column_stack((x,y,z)).astype(np.float32)
                normal /= np.maximum(1e-8,np.linalg.norm(normal,axis=1))[:,None]
                channels[4] = normal
            elif slot in (20,21):
                size = w if w<4 else w//4
                channels[slot] = self.array(at,f"<u{size}",n*w//size).reshape(n,-1)&4095
            else:
                channels[slot] = self.array(at,"u1",n*w).reshape(n,w)
        return xyz,faces,channels

    def parts(self,off,slot):
        if not self.u(off+80+slot*8,"Q"):
            return
        lst = self.ptr(off+80+slot*8)
        for model in self.pointers(lst,self.u(lst+8,"H")):
            shaders = self.ptr(model+32) if self.u(model+32,"Q") else None
            for i,g in enumerate(self.pointers(model+8,self.u(model+54,"H"))):
                yield (self.u(shaders+i*2,"H") if shaders is not None else 0), self.mesh(g)


    def wheel_bounds(self, hashes):
        result = {}
        try:
            groups = self.ptr(32)
            children = self.ptr(40)
            bounds = self.ptr(self.ptr(self.ptr(16)+32)+112)
            for i in range(self.u(52,"H")):
                group = groups+112*i
                key = self.u(group+8)
                if key not in hashes:
                    continue
                child = children+80*self.u(group+26,"H")
                bound = self.ptr(bounds+8*self.u(child+74,"H"))
                width,radius = self.u(bound+32,"f"), self.u(bound+40,"f")
                if self.u(bound+16,"B") == 8 and 0.001 < width < 1 and 0.05 < radius < 3:
                    result[hashes[key]] = width,radius
        except (ValueError,struct.error):
            pass
        return result

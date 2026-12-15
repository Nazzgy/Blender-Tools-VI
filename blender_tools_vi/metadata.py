"""Small PSO reader for the vehicle configuration and rendering tables."""
import struct


class PSO:
    def __init__(self, data, virtual):
        self.data = data
        if data[16:20] != b"0DRP":
            raise ValueError("Invalid vehicle metadata")

        def offset(at):
            ptr = self.val(at, "Q")
            if ptr >> 28 == 5:
                return ptr & 0xFFFFFFF
            if ptr >> 28 == 6:
                return virtual + (ptr & 0xFFFFFFF)
            raise ValueError("Invalid metadata region")

        self.types = {}
        for i in range(self.val(72, "H")):
            pos = offset(40) + 32*i
            count = self.val(pos+30,"H")
            fields = {}
            if count:
                base = offset(pos+16)
                for j in range(count):
                    k, off = struct.unpack_from("<II", data, base+j*16)
                    fields[k] = off
            self.types[self.val(pos)] = (self.val(pos+24), fields)
        self.regions = []
        for i in range(self.val(76,"H")):
            pos = offset(56) + i*16
            key, length = struct.unpack_from("<II", data, pos)
            self.regions.append((key,length,offset(pos+8) if length else 0))

    def val(self, offset, fmt="I"):
        return struct.unpack_from("<"+fmt, self.data, offset)[0]

    def rows(self, kind):
        if kind in self.types:
            stride, fields = self.types[kind]
            for k, length, off in self.regions:
                if k == kind and stride:
                    for pos in range(off, off+length-stride+1, stride):
                        yield pos, fields

    def array(self, pos, stride=4):
        count, _, ref = struct.unpack_from("<IIQ",self.data,pos)
        if not count:
            return range(0)
        index = (ref & 0xfffff) - 1
        if not 0 <= index < len(self.regions):
            raise ValueError("Invalid PSO reference")
        _, length, start = self.regions[index]
        off = (ref >> 20) & ((1 << 36)-1)
        if off + count*stride > length:
            raise ValueError("PSO array exceeds its region")
        return range(start+off, start+off+count*stride, stride)

    def values(self, pos, fmt="I"):
        return [self.val(off,fmt) for off in self.array(pos,struct.calcsize("<"+fmt))]

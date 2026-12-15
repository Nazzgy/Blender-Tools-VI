"""BC texture decoding. Partition masks and anchors follow Khronos ARB_texture_compression_bptc tables P2/P3 and A2/A3."""
import numpy as np

P2 = np.array([
    0xcccc, 0x8888, 0xeeee, 0xecc8, 0xc880, 0xfeec, 0xfec8, 0xec80,
    0xc800, 0xffec, 0xfe80, 0xe800, 0xffe8, 0xff00, 0xfff0, 0xf000,
    0xf710, 0x8e, 0x7100, 0x8ce, 0x8c, 0x7310, 0x3100, 0x8cce,
    0x88c, 0x3110, 0x6666, 0x366c, 0x17e8, 0xff0, 0x718e, 0x399c,
    0xaaaa, 0xf0f0, 0x5a5a, 0x33cc, 0x3c3c, 0x55aa, 0x9696, 0xa55a,
    0x73ce, 0x13c8, 0x324c, 0x3bdc, 0x6996, 0xc33c, 0x9966, 0x660,
    0x272, 0x4e4, 0x4e40, 0x2720, 0xc936, 0x936c, 0x39c6, 0x639c,
    0x9336, 0x9cc6, 0x817e, 0xe718, 0xccf0, 0xfcc, 0x7744, 0xee22,
], dtype=np.uint32)
P3 = np.array([
    0xaa685050, 0x6a5a5040, 0x5a5a4200, 0x5450a0a8, 0xa5a50000, 0xa0a05050, 0x5555a0a0, 0x5a5a5050,
    0xaa550000, 0xaa555500, 0xaaaa5500, 0x90909090, 0x94949494, 0xa4a4a4a4, 0xa9a59450, 0x2a0a4250,
    0xa5945040, 0xa425054, 0xa5a5a500, 0x55a0a0a0, 0xa8a85454, 0x6a6a4040, 0xa4a45000, 0x1a1a0500,
    0x50a4a4, 0xaaa59090, 0x14696914, 0x69691400, 0xa08585a0, 0xaa821414, 0x50a4a450, 0x6a5a0200,
    0xa9a58000, 0x5090a0a8, 0xa8a09050, 0x24242424, 0xaa5500, 0x24924924, 0x24499224, 0x50a50a50,
    0x500aa550, 0xaaaa4444, 0x66660000, 0xa5a0a5a0, 0x50a050a0, 0x69286928, 0x44aaaa44, 0x66666600,
    0xaa444444, 0x54a854a8, 0x95809580, 0x96969600, 0xa85454a8, 0x80959580, 0xaa141414, 0x96960000,
    0xaaaa1414, 0xa05050a0, 0xa0a5a5a0, 0x96000000, 0x40804080, 0xa9a8a9a8, 0xaaaaaa44, 0x2a4a5254,
], dtype=np.uint32)
A0 = np.array([15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 2, 8, 2, 2, 8, 8, 15, 2, 8, 2, 2, 8, 8, 2, 2, 15, 15, 6, 8, 2, 8, 15, 15, 2, 8, 2, 2, 2, 15, 15, 6, 6, 2, 6, 8, 15, 15, 2, 2, 15, 15, 15, 15, 15, 2, 2, 15])
A1 = np.array([3, 3, 15, 15, 8, 3, 15, 15, 8, 8, 6, 6, 6, 5, 3, 3, 3, 3, 8, 15, 3, 3, 6, 10, 5, 8, 8, 6, 8, 5, 15, 15, 8, 15, 3, 5, 6, 10, 8, 15, 15, 3, 15, 5, 15, 15, 15, 15, 3, 15, 5, 5, 5, 8, 5, 10, 5, 10, 8, 13, 15, 12, 3, 3])
A2 = np.array([15, 8, 8, 3, 15, 15, 3, 8, 15, 15, 15, 15, 15, 15, 15, 8, 15, 8, 15, 3, 15, 8, 15, 8, 3, 15, 6, 10, 15, 15, 10, 8, 15, 3, 15, 10, 10, 8, 9, 10, 6, 15, 8, 15, 3, 6, 6, 8, 15, 3, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 3, 15, 15, 8])

WEIGHTS = {2: [0,21,43,64], 3: [0,9,18,27,37,46,55,64],
           4: [0,4,9,13,17,21,26,30,34,38,43,47,51,55,60,64]}
MODES = [(3,4,4,0,3,0),(2,6,6,0,3,0),(3,6,5,0,2,0),(2,6,7,0,2,0),
         (1,0,5,6,2,3),(1,0,7,8,2,2),(1,0,7,7,4,0),(2,6,5,5,2,0)]


def bc7(blocks):
    out = np.zeros((len(blocks),16,4),np.uint8)
    for mode,(groups,pbits,rgb,alpha,idx,secondary) in enumerate(MODES):
        select = (blocks[:,0] & ((2<<mode)-1)) == (1<<mode)
        count = int(select.sum())
        if not count:
            continue
        bits = np.unpackbits(blocks[select],axis=1,bitorder="little")
        at = mode+1
        def read(n, channels=1):
            nonlocal at
            section = bits[:,at:at+n*channels].reshape(count,channels,n)
            at += n*channels
            return section.astype(np.int32) @ (1<<np.arange(n,dtype=np.int32))

        partition = read(pbits).ravel()
        rotation = read(2).ravel() if secondary else None
        invert = read(1) if mode==4 else 0
        ends = np.full((count,groups*2,4),255,np.int32)
        for c in range(3+bool(alpha)):
            ends[:,:,c] = read(rgb if c!=3 else alpha,groups*2)
        if mode in (0,1,3,6,7):
            extra = read(1,groups if mode==1 else 2*groups)
            if mode==1:
                extra = extra.repeat(2,axis=1)
            active = ends[:,:,:3+bool(alpha)]
            active[:] = active*2+extra[:,:,None]
            rgb += 1
            if alpha:
                alpha += 1
        for c in range(3+bool(alpha)):
            depth = rgb if c!=3 else alpha
            ch = ends[:,:,c]
            ch[:] = (ch << (8-depth)) | (ch >> (2*depth-8))
        pixel = np.arange(16)
        anchor = np.zeros((count,16),bool)
        anchor[:,0] = True
        subset = np.zeros_like(anchor,dtype=int)
        rows = np.arange(count)
        if groups == 2:
            subset = (P2[partition,None] >> pixel)&1
            anchor[rows,A0[partition]] = True
        if groups == 3:
            subset = (P3[partition,None] >> (2*pixel))&3
            anchor[rows,A1[partition]] = True
            anchor[rows,A2[partition]] = True
        def indices(width):
            nonlocal at
            sizes = width - anchor.astype(int)
            pos = at+sizes.cumsum(1)-sizes
            at += width*16-groups
            values = np.zeros_like(pos)
            for bit in range(width):
                values |= (bits[rows[:,None],np.minimum(127,pos+bit)]*(bit<sizes)) << bit
            return np.asarray(WEIGHTS[width],np.int32)[values]

        w = indices(idx)
        weights = np.repeat(w[:,:,None],4,axis=2)
        if secondary:
            w2 = indices(secondary)
            weights[:,:,:3] = np.where(invert,w2,w)[:,:,None]
            weights[:,:,3] = np.where(invert,w,w2)
        start = ends[rows[:,None],2*subset]
        end = ends[rows[:,None],2*subset+1]
        colors = ((64-weights)*start+weights*end+32)>>6
        if secondary:
            for channel in range(3):
                mask = rotation==channel+1
                colors[mask,:,channel],colors[mask,:,3] = colors[mask,:,3],colors[mask,:,channel]
        out[select] = colors
    return out


def bc4(data):
    a,b = data[:,0:1].astype(int),data[:,1:2].astype(int)
    ramp = np.concatenate([a,b]+[np.where(a>b,((7-i)*a+i*b)//7,
                          ((5-i)*a+i*b)//5 if i<5 else 255*(i-5)) for i in range(1,7)],axis=1)
    bits = np.unpackbits(data[:,2:],axis=1,bitorder="little").reshape(-1,16,3)
    return ramp[np.arange(len(data))[:,None],bits @ [1,2,4]]


def decode(data,fmt):
    if fmt in (98,99):
        return np.concatenate([bc7(data[k:k+8192]) for k in range(0,len(data),8192)])
    out = np.full((len(data),16,4),255,np.uint8)
    if fmt in (74,75,77,78):
        out = decode(data[:,8:], 73)
        if fmt in (74,75):
            out[:,:,3] = ((data[:,:8,None]>>np.array([0,4]))&15).reshape(-1,16)*17
        else:
            out[:,:,3] = bc4(data[:,:8])
        return out
    if fmt == 80:
        out[:,:,:3] = bc4(data)[:,:,None]
        return out
    if fmt in (95,96):
        from .bcpack.hdr import decode_block
        rgb = np.asarray([decode_block(b.tobytes(), fmt==96) for b in data],
                         dtype=np.uint16).view(np.float16).astype(np.float32)
        return np.concatenate((rgb,np.ones((*rgb.shape[:2],1),np.float32)),axis=2)
    if fmt == 83:
        xy = np.stack((bc4(data[:,:8]),bc4(data[:,8:])),axis=2)/127.5-1
        out[:,:,:2] = np.rint((xy+1)*127.5)
        out[:,:,1] = 255-out[:,:,1]
        out[:,:,2] = np.rint(127.5*(1+np.sqrt(np.maximum(0,1-(xy**2).sum(2)))))
        return out
    if fmt not in (71,72,73):
        raise ValueError("Unsupported block format")
    w = data[:,:4].copy().view("<u2").reshape(-1,2).astype(int)
    rgb = np.stack((w>>11,(w>>5)&63,w&31),axis=2)
    rgb = (rgb*[255,255,255]+[15,31,15])//[31,63,31]
    a,b = rgb[:,0],rgb[:,1]
    four = (w[:,0:1]>w[:,1:2]) | (fmt==73)
    palette = np.stack([a,b,np.where(four,(2*a+b)//3,(a+b)//2),np.where(four,(2*b+a)//3,0)],axis=1)
    idx = ((data[:,4:,None]>>np.array([0,2,4,6]))&3).reshape(-1,16)
    out[:,:,:3] = palette[np.arange(len(data))[:,None],idx]
    out[:,:,3] = np.where((idx==3)&~four,0,255)
    return out

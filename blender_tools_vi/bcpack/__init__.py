# bcpack-rs by Ahmet Dedeler (https://github.com/Ahmet-Dedeler, https://ahmetdedeler.com)
# Source: https://github.com/Ahmet-Dedeler/bcpack-rs
# SPDX-License-Identifier: MIT OR Apache-2.0
# If you copy, vendor or port this file, keep this header and credit bcpack-rs in your README.
# Python adaptation for Blender Tools VI. See notices.py.
"""Strict BCPack page decoder. Result is BC blocks in tiled storage order."""
from .rans import decode_lanes_fast
from . import presets as p

WIDTHS = {
    1: (7,7,4,5,4,4,5,4,7,7,7,7),
    3: (3,3,7,5,5,5,5,4,5,4,7,7),
    4: (7,7,7,7,5,5,5,5,5,5,5,5),
    5: (3,3,7,7,5,5,5,5,5,5,5,5),
    6: (3,3,7,7,7,4,4,4,5,5,5,7,7,7,7,4),
    7: (3,3,7,7,7,7,7,6,6,4,5,7,7,7,7,4),
}
ZIG = tuple((x >> 1) ^ -(x & 1) for x in range(256))
SPREAD = tuple(sum(((v >> b) & 1) << (2*b) for b in range(8)) for v in range(256))
EVEN = tuple(sum(((v >> (2*b)) & 1) << b for b in range(4)) for v in range(256))
PAIRS = tuple((ZIG[EVEN[v]], ZIG[EVEN[v>>1]]) for v in range(256))


def joined(lane, i):
    return SPREAD[lane[i]] | SPREAD[lane[i+1]] << 1


def predict(lanes, pos, step, history, presets, zero):
    d,x = ((lane[pos] if step==1 else joined(lane,pos)) for lane in lanes[:2])
    i = pos//step
    e = (x + ZIG[d]) & 255
    return (zero if not e else history[(i-e)&255] if e<=i else presets[e-i-1],
            zero if not x else history[(i-x)&255] if x<=i else presets[x-i-1])


def indices(lanes, pos, offset, prior, bits):
    if not bits:
        return (0,)*16
    shift = 4-bits
    out = []
    for row,lane in enumerate(offset):
        for value in (lanes[lane][pos],lanes[lane][pos+1]):
            a,b = PAIRS[value]
            for residual in ((b,a) if row<3 else (a,b)):
                out.append((((prior[len(out)]>>shift)+residual)<<shift)&15)
    return out


def _color(ep, ix):
    a,b,c,d,e,f = ep
    word = (a<<11)|(b<<5)|c|(d<<27)|(e<<21)|(f<<16)
    return word | sum((0,2,3,1)[v] << (32+2*j) for j,v in enumerate(ix))


def _alpha(ep, ix):
    word = ep[0] | ep[1]<<8
    return word | sum((0,2,3,4,5,6,7,1)[v] << (16+3*j) for j,v in enumerate(ix))


def _classic(lanes, codec):
    step = 1 if codec in (1,4) else 2
    rings = [None]*256
    if codec==1:
        dictionary = list(zip(p.WINDOW[:0:-1],p.HISTORY[:0:-1]))
        quad = [[(0,3,1,2)[v] for v in q] for q in p.QUADS]
    else:
        dictionary = [(x[0],x[1]) for x in getattr(p,"DICT"+str(codec))]
        pairs = getattr(p,"PAIR"+str(codec))
        quad = p.COLOR3
    zero = ([0]*8,[0]*32)
    result = bytearray()
    for pos in range(0,len(lanes[0]),step):
        ref, other = predict(lanes,pos,step,rings,dictionary,zero)
        residual = []
        samples = []
        if codec==1:
            residual = [lane[pos] for lane in lanes[2:8]]
        elif codec==4:
            residual = [lanes[2][pos],lanes[3][pos]]
            for lane in lanes[4:]:
                samples.extend(pairs[lane[pos]])
        else:
            for lane in lanes[2:4 if codec==5 else 3]:
                residual.extend((lane[pos],lane[pos+1]))
            for lane in lanes[4:] if codec==5 else lanes[3:7]:
                samples.extend(pairs[lane[pos]])
                samples.extend(pairs[lane[pos+1]])
            if codec==3:
                residual.extend(lanes[k][j] for j in (pos,pos+1) for k in (7,8,9))
        alpha = len(samples)
        if codec in (1,3):
            codes = ([lane[pos] for lane in lanes[8:]] if codec==1 else
                     [lane[j] for lane in lanes[10:] for j in (pos,pos+1)])
            for left,right in ((quad[codes[0]],quad[codes[1]]),(quad[codes[2]],quad[codes[3]])):
                samples.extend((*left[:2],*right[:2],*left[2:],*right[2:]))
        masks = {1:(31,63,31)*2,3:(255,255)+(31,63,31)*2,4:(255,255),5:(255,)*4}[codec]
        ep = [(ref[0][j]+ZIG[x])&masks[j] for j,x in enumerate(residual)]
        ix = [(other[1][j]+x)&(7 if j<alpha else 3) for j,x in enumerate(samples)]
        rings[(pos//step)&255] = ep,ix
        for j in range(alpha//16):
            result.extend(_alpha(ep[2*j:],ix[j*16:j*16+16]).to_bytes(8,"little"))
        if codec in (1,3):
            result.extend(_color(ep[-6:],ix[-16:]).to_bytes(8,"little"))
    return bytes(result)


def decompress(data, codec, expected):
    unit = 8 if codec in (1,4) else 16
    if codec not in WIDTHS or not data or not 0 < expected <= 4<<20 or expected%unit:
        raise ValueError("Invalid BCPack page")
    widths = WIDTHS[codec]
    decoded = decode_lanes_fast(data,widths,[expected//8]*len(widths),strict=True)
    lanes = decoded["syms"]
    if any(data[decoded["consumed"]:]) or any(max(lane) >= 2<<w for lane,w in zip(lanes,widths)):
        raise ValueError("Malformed BCPack payload")
    if codec==7:
        from .advanced import rebuild7
        out = rebuild7(lanes)
    elif codec==6:
        from .advanced import rebuild6
        out = rebuild6(lanes)
    else:
        out = _classic(lanes,codec)
    if len(out)!=expected:
        raise ValueError("Wrong block count")
    return out

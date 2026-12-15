# bcpack-rs by Ahmet Dedeler (https://github.com/Ahmet-Dedeler, https://ahmetdedeler.com)
# Source: https://github.com/Ahmet-Dedeler/bcpack-rs
# SPDX-License-Identifier: MIT OR Apache-2.0
# If you copy, vendor or port this file, keep this header and credit bcpack-rs in your README.
# Python adaptation for Blender Tools VI. See notices.py.
"""Reconstruct BC6H/BC7 predictors before undoing the texture tile layout."""
from functools import lru_cache

from . import ZIG, indices, joined, predict, presets
from .hdr_tables import MODE_READS, PARTITIONS, ACTUAL_BITS

ROWS = ((11,12,13,14),(6,7,8,10))
SUBSETS = (3,2,3,2,1,1,1,2)
INDEX_BITS = ((3,0),(3,0),(2,0),(2,0),(3,2),(2,2),(4,0),(2,0))
RATES = ((5,4,4,0),(7,6,6,0),(5,5,5,0),(8,7,7,0),
         (5,5,5,6),(7,7,7,8),(8,7,7,7),(6,5,5,5))


@lru_cache(maxsize=285)
def layout(code):
    from ..blocks import A0, A1, A2
    if code not in presets.CONTROL:
        raise ValueError("Invalid BC7 control")
    mode,part,rotation,swap = presets.CONTROL[code]
    count = SUBSETS[mode]
    bits = list(RATES[mode])
    order = [0,1,2,3]
    if rotation:
        order[3],order[rotation-1] = order[rotation-1],3
        bits[3],bits[rotation-1] = bits[rotation-1],bits[3]
    word = 1<<mode
    at = mode+1
    word |= part<<at
    at += (4,6,6,6,0,0,0,6)[mode]
    if mode in (4,5):
        word |= (rotation | (swap<<2)) << at
        at += 2+(mode==4)
    channels = ((2,3,4,5),(6,7,8,9),(10,5,9,None))
    fields = []
    pbits = mode in (0,1,3,6,7)
    for channel in order:
        rate = bits[channel]
        if not rate:
            continue
        drop = int(channel==0 and pbits)
        for group in range(count):
            for end in (0,1):
                col = 2*channel+end
                fields.append((group*8+col,col,channels[group][channel],end,
                               rate,drop,at))
                at += rate-drop
    if pbits:
        p_start = at
        at += count if mode==1 else 2*count
    else:
        p_start = 0
    anchors = {0}
    if count==2:
        anchors.add(int(A0[part]))
    if count==3:
        anchors.update((int(A1[part]),int(A2[part])))
    planes = []
    for plane in ((1,0) if mode==4 else (0,1)):
        width = INDEX_BITS[mode][plane]
        if width:
            slots = []
            for pixel in range(16):
                length = width-int(pixel in anchors)
                slots.append((at,(1<<length)-1))
                at += length
            planes.append((plane,width,slots))
    if at!=128:
        raise ValueError("Invalid BC7 layout")
    return word,fields,planes,count,mode,p_start


def rebuild7(lanes):
    dictionary = [(n, bytes.fromhex(ep), (bytes.fromhex(ix[:32]),bytes.fromhex(ix[32:])))
                  for n,ep,ix,_,_ in presets.DICT7]
    zero = (1,bytes(24),(bytes(16),bytes(16)))
    ring = [zero]*256
    result = bytearray()
    for pos in range(0,len(lanes[0]),2):
        control = lanes[15][pos] | (lanes[15][pos+1]<<5)
        word,fields,planes,count,mode,p_start = layout(control)
        (previous,base,_),(_,_,reference) = predict(lanes,pos,2,ring,dictionary,zero)
        endpoints = bytearray(24)
        for idx,col,lane,end,rate,drop,at in fields:
            value = (base[idx if idx<8*previous else col] >> (8-rate)) + ZIG[lanes[lane][pos+end]]
            value &= (1<<rate)-1
            endpoints[idx] = value << (8-rate)
            word |= (value>>drop)<<at
            if drop and (mode!=1 or not end):
                word |= (value&1) << (p_start + (idx//8 if mode==1 else 2*(idx//8)+end))
        current = [zero[2][0],zero[2][1]]
        for plane,width,slots in planes:
            row = indices(lanes,pos,ROWS[plane],reference[plane],width)
            current[plane] = row
            for value,(at,mask) in zip(row,slots):
                word |= ((value>>(4-width))&mask)<<at
        ring[(pos//2)&255] = count,endpoints,current
        result.extend(word.to_bytes(16,"little"))
    return bytes(result)


def rebuild6(lanes):
    dictionary = [(ep,[x&15 for x in ix]) for ep,ix in zip(presets.ENDPOINTS6,presets.INDICES6)]
    ring = [dictionary[0]]*256
    result = bytearray()
    modes = {mode:(tag,ops) for tag,(mode,ops) in MODE_READS.items()}
    for pos in range(0,len(lanes[0]),2):
        mode,part = lanes[15][pos],lanes[15][pos+1]
        if mode not in modes or (mode>=10 and part):
            raise ValueError("Invalid BC6H control")
        (base,_),(_,prior) = predict(lanes,pos,2,ring,dictionary[1:],dictionary[0])
        ep = []
        fields = {}
        for c,ch in enumerate("rgb"):
            raw = (joined(lanes[2+c],pos),joined(lanes[5+c],pos),
                   lanes[8+c][pos],lanes[8+c][pos+1])
            row = []
            for j,sym in enumerate(raw):
                shift = 16-ACTUAL_BITS[c+1 if j else 0][mode]
                delta = (sym>>1) ^ -(sym&1)
                value = (((base[c][j]>>shift)+delta)<<shift)&65535
                row.append(value)
                fields[ch,j] = (value^32768)>>shift
            if mode>=10:
                signed = (row[0]^32768)-32768
                row[2] = ((signed>>(16-ACTUAL_BITS[0][mode]))<<shift)&65535
                row[3] = row[1]
            ep.append(row)
        width = 4 if mode>=10 else 3
        ix = indices(lanes,pos,ROWS[0],prior,width)
        ring[(pos//2)&255] = ep,ix
        word,ops = modes[mode]
        at = 2 if mode<2 else 5
        for op in ops:
            if op[0]=="p":
                value,n = part,op[1]
            else:
                ch,j,_,n,shift = op
                value = fields[ch,j]>>shift
            word |= (value&((1<<n)-1))<<at
            at += n
        for i,v in enumerate(ix):
            anchor = (i==0) if mode>=10 else bool(PARTITIONS[part][i]&128)
            n = width-int(anchor)
            word |= (((v^8)>>(4-width))&((1<<n)-1))<<at
            at += n
        if at!=128:
            raise ValueError("Invalid BC6H layout")
        result.extend(word.to_bytes(16,"little"))
    return bytes(result)

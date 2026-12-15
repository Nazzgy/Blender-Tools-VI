# bcpack-rs by Ahmet Dedeler (https://github.com/Ahmet-Dedeler, https://ahmetdedeler.com)
# Source: https://github.com/Ahmet-Dedeler/bcpack-rs
# SPDX-License-Identifier: MIT OR Apache-2.0
# If you copy, vendor or port this file, keep this header and credit bcpack-rs in your README.
"""Entropy models adapted for Blender. See notices.py."""
from .tables import BASE_TABLE, FREQ_TABLE, RF_TABLE, RN_TABLE, RS_TABLE

L = 1 << 24
LEGAL = (L, L >> 8, L >> 16)
FEED_WINDOW = 8

# BC1 lane layout: alphabet_bits = symbol width - 1 (the Verilog `alphabet_bits` input)
BC1_ALPHABET_BITS = (7, 7, 4, 5, 4, 4, 5, 4, 7, 7, 7, 7)
BC1_ENDPOINT_WIDTHS = (5, 6, 5, 5, 6, 5)   # lanes 2..7 = R0 G0 B0 R1 G1 B1

IDLE, HDR0, HDR1, HDR2, PROC, DRAIN = range(6)


class BCPackError(ValueError):
    pass


# ---------------------------------------------------------------------------
# Model (mdu_minirans.v inverse / forward paths)
# ---------------------------------------------------------------------------
class Model:
    def __init__(self, eab, q):
        self.eab, self.q = eab, q
        self.base = BASE_TABLE[eab][q]
        self.freq = FREQ_TABLE[eab][q]
        self.rf = RF_TABLE[eab][q]
        self.rs = RS_TABLE[eab][q]
        self.rn = RN_TABLE[eab][q]
        self.nseg = eab + 2           # segment k is enabled iff eab >= k - 1

    def inverse(self, cf):
        """Symbol for the low 16 state bits: comparator chain, then reciprocal divide."""
        b = self.base
        seg = 0
        for k in range(self.nseg - 1, 0, -1):
            if cf >= b[k]:
                seg = k
                break
        base_x = 0 if seg == 0 else 1 << (seg - 1)
        dist = ((cf - b[seg]) + self.rn[seg]) & 0xFFFF
        steps = (((dist * self.rf[seg]) & 0xFFFFFFFF) >> 15 >> self.rs[seg]) & 0x1FF
        return (base_x + steps) & 0x1FF

    def forward(self, sym):
        """(freq, cumulative freq) of sym; slot 0 is reserved (cf 0 -> f-1, 1)."""
        if sym < 0 or sym >= 512:
            raise ValueError("rANS symbol %d out of range (must be 0..511)" % sym)
        seg = sym.bit_length()
        st = 0 if seg == 0 else 1 << (seg - 1)
        fa = self.freq[seg]
        cfa = (self.base[seg] + fa * (sym - st)) & 0xFFFF
        if cfa == 0:
            return (fa - 1) & 0xFFFF, 1
        return fa, cfa


_MODELS = {}


def model(eab, q):
    m = _MODELS.get((eab, q))
    if m is None:
        m = _MODELS[(eab, q)] = Model(eab, q)
    return m

"""Bit-accurate model of the scan-test vehicle (src/cut_core.v).

Shared by the cocotb testbench and the demo-board tester. Runs unchanged on
CPython and MicroPython.
"""

CHAIN = 17          # scan_in -> b[0..7] -> acc[0..7] -> cy -> scan_out
CHAIN_MASK = (1 << CHAIN) - 1
HOLD, LOAD, ADD, ROTX = 0, 1, 2, 3
FAULTS = (1, 2, 3)  # injected stuck-at faults; 0 selects the fault-free circuit


class Model:
    """One copy of the circuit under test, with an optional injected fault."""

    def __init__(self, fault=0):
        self.fault = fault
        self.b = self.acc = self.cy = 0

    def set_state(self, q):
        self.b, self.acc, self.cy = q & 0xFF, (q >> 8) & 0xFF, (q >> 16) & 1

    def state(self):
        return self.b | (self.acc << 8) | (self.cy << 16)

    def outputs(self):
        """{zero, cy, out[3:0]} as driven on uo_out[5:0] / uio_out[5:0]."""
        out = ((self.acc >> 4) ^ self.acc) & 0xF
        return out | (self.cy << 4) | ((1 if self.acc == 0 else 0) << 5)

    def step(self, d, op):
        b, acc, cy = self.b, self.acc, self.cy
        b_n, acc_n, cy_n = b, acc, cy
        if op == LOAD:
            b_n = ((b << 4) | d) & 0xFF
        elif op == ADD:
            c, s = cy, 0
            for i in range(8):
                if i == 4 and self.fault == 1:
                    c = 0
                ai, bi = (acc >> i) & 1, (b >> i) & 1
                s |= (ai ^ bi ^ c) << i
                c = (ai & bi) | (bi & c) | (ai & c)
            acc_n, cy_n = s, c
        elif op == ROTX:
            acc_n = ((((acc << 1) & 0xFF) | ((acc >> 7) ^ cy)) ^ b) & 0xFF
            cy_n = acc >> 7
        if self.fault == 2:
            acc_n |= 0x20
        if self.fault == 3:
            b_n &= 0xBF
        self.b, self.acc, self.cy = b_n, acc_n, cy_n


class Rng:
    """xorshift32: the same pattern sequence on the host and on the board."""

    def __init__(self, seed=1):
        self.s = (seed & 0xFFFFFFFF) or 1
        for _ in range(8):       # mix small seeds before first use
            self.bits(1)

    def bits(self, n):
        s = self.s
        s ^= (s << 13) & 0xFFFFFFFF
        s ^= s >> 17
        s ^= (s << 5) & 0xFFFFFFFF
        self.s = s
        return s >> (32 - n)

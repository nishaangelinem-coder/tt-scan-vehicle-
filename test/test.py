"""cocotb tests for the Tiny Tapeout scan-test vehicle."""
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge

CHAIN = 17  # scan_in -> b[0..7] -> acc[0..7] -> cy -> scan_out
HOLD, LOAD, ADD, ROTX = 0, 1, 2, 3


class Model:
    """Bit-accurate model of cut_core, including the injected faults."""

    def __init__(self, fault=0):
        self.fault = fault
        self.b = self.acc = self.cy = 0

    def set_state(self, q):
        self.b, self.acc, self.cy = q & 0xFF, (q >> 8) & 0xFF, (q >> 16) & 1

    def state(self):
        return self.b | (self.acc << 8) | (self.cy << 16)

    def outputs(self):
        out = ((self.acc >> 4) ^ self.acc) & 0xF
        return out | (self.cy << 4) | ((self.acc == 0) << 5)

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
            b_n &= ~0x40 & 0xFF
        self.b, self.acc, self.cy = b_n, acc_n, cy_n


def drive(dut, d=0, op=HOLD, scan_en=0, scan_in=0):
    dut.ui_in.value = d | (op << 4) | (scan_en << 6) | (scan_in << 7)


async def start(dut, fault=0):
    cocotb.start_soon(Clock(dut.clk, 100, unit="ns").start())
    dut.ena.value = 1
    dut.uio_in.value = fault << 6
    drive(dut)
    dut.rst_n.value = 0
    for _ in range(3):
        await FallingEdge(dut.clk)
    dut.rst_n.value = 1


async def scan_load(dut, q):
    """Shift a 17-bit state into the chain (bit 16 goes in first)."""
    for i in reversed(range(CHAIN)):
        drive(dut, scan_en=1, scan_in=(q >> i) & 1)
        await FallingEdge(dut.clk)


async def scan_unload(dut):
    """Shift the chain out (bit 16 comes out first); zeros are shifted in."""
    q = 0
    for i in reversed(range(CHAIN)):
        q |= ((int(dut.uo_out.value) >> 6) & 1) << i
        drive(dut, scan_en=1, scan_in=0)
        await FallingEdge(dut.clk)
    return q


async def scan_pattern(dut, q, d, op):
    """One scan test: load, apply inputs, capture, unload.
    Returns (primary outputs before capture, captured state)."""
    await scan_load(dut, q)
    drive(dut, d=d, op=op)
    await FallingEdge(dut.clk)          # capture clock
    po = int(dut.uo_out.value) & 0x3F   # outputs of the captured state
    return po, await scan_unload(dut)


@cocotb.test()
async def test_reset_and_pins(dut):
    await start(dut)
    await FallingEdge(dut.clk)
    assert int(dut.uio_oe.value) == 0x3F
    assert int(dut.uo_out.value) == 0xA0   # match=1, zero=1, rest 0
    assert int(dut.uio_out.value) == 0x20  # reference copy: zero=1


@cocotb.test()
async def test_functional_both_copies(dut):
    """Random functional operation: scan copy, reference copy and model agree."""
    await start(dut)
    rng, m = random.Random(1), Model()
    for _ in range(3000):
        d, op = rng.randrange(16), rng.choice([HOLD, LOAD, LOAD, ADD, ADD, ROTX])
        drive(dut, d=d, op=op)
        await FallingEdge(dut.clk)
        m.step(d, op)
        uo = int(dut.uo_out.value)
        assert uo & 0x3F == m.outputs()
        assert int(dut.uio_out.value) & 0x3F == m.outputs()
        assert uo >> 7 == 1, "match flag dropped in functional mode"


@cocotb.test()
async def test_scan_shift(dut):
    """Chain integrity: what is shifted in comes back out unchanged."""
    await start(dut)
    rng = random.Random(2)
    for q in [0, (1 << CHAIN) - 1, 0x0AAAA, 0x15555] + [rng.getrandbits(CHAIN) for _ in range(20)]:
        await scan_load(dut, q)
        assert await scan_unload(dut) == q


@cocotb.test()
async def test_scan_does_not_touch_reference(dut):
    """The reference copy ignores scan_en and scan_in."""
    await start(dut)
    await scan_load(dut, 0x1FFFF)
    assert int(dut.uio_out.value) & 0x3F == 0x20
    assert int(dut.uo_out.value) >> 7 == 0  # copies now differ


@cocotb.test()
async def test_scan_capture(dut):
    """Load-capture-unload patterns match the fault-free model."""
    await start(dut)
    rng = random.Random(3)
    for _ in range(300):
        q, d, op = rng.getrandbits(CHAIN), rng.randrange(16), rng.randrange(4)
        m = Model()
        m.set_state(q)
        m.step(d, op)
        po, cap = await scan_pattern(dut, q, d, op)
        assert cap == m.state(), f"q={q:05x} d={d} op={op}"
        assert po == m.outputs()


@cocotb.test()
async def test_injected_faults(dut):
    """Each injected fault matches its model and is caught by scan patterns."""
    for fault in (1, 2, 3):
        await start(dut, fault)
        rng, detected = random.Random(10 + fault), 0
        for _ in range(200):
            q, d, op = rng.getrandbits(CHAIN), rng.randrange(16), rng.randrange(4)
            good, bad = Model(), Model(fault)
            for m in (good, bad):
                m.set_state(q)
                m.step(d, op)
            _, cap = await scan_pattern(dut, q, d, op)
            assert cap == bad.state(), f"fault {fault}: silicon model mismatch"
            detected += cap != good.state()
        dut._log.info(f"fault {fault}: detected by {detected}/200 random scan patterns")
        assert detected > 0, f"fault {fault} escaped every pattern"

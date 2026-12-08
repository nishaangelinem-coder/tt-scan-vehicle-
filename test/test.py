"""cocotb tests for the Tiny Tapeout scan-test vehicle."""
import os
import random
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, Timer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tester"))
from scan_model import Model, CHAIN, HOLD, LOAD, ADD, ROTX  # noqa: E402
from fake_board import FakeBoard  # noqa: E402
import scan_tester  # noqa: E402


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


@cocotb.test()
async def test_demo_board_tester_sequence(dut):
    """Replay the demo-board tester's exact pin sequence against the design.

    tester/scan_tester.py is run on the simulated chip, which records every
    pin write, clock and read. The same sequence must give the same reads here."""
    board = FakeBoard()
    assert scan_tester.run(io=board)
    await start(dut)
    reads = 0
    for op, value in board.trace:
        if op == "ui":
            dut.ui_in.value = value
        elif op == "fault":
            dut.uio_in.value = value << 6
        elif op == "clock":
            await FallingEdge(dut.clk)
        elif op == "reset":
            dut.rst_n.value = 0
            for _ in range(3):
                await FallingEdge(dut.clk)
            dut.rst_n.value = 1
        else:
            await Timer(1, unit="ns")       # let pin writes settle before sampling
            got = int(dut.uo_out.value) if op == "uo" else int(dut.uio_out.value) & 0x3F
            assert got == value, f"{op} read {reads}: design {got:#04x}, tester expected {value:#04x}"
            reads += 1
    dut._log.info(f"replayed {len(board.trace)} tester operations, {reads} reads matched")

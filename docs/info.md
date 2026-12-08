## How it works

The chip holds two copies of the same 17-flop circuit. One copy has a scan
chain; the other does not. Both receive the same inputs, so the cost of scan
and the quality of a test-pattern set can be measured on one die.

The circuit is an accumulator datapath: an 8-bit operand register `b`, an
8-bit accumulator `acc` and a carry flag. Only `acc[7:4] ^ acc[3:0]`, the
carry and a zero flag reach the pins, which makes the block hard to test
functionally.

| `op` | Action |
|---|---|
| 00 | hold |
| 01 | shift nibble `d` into `b`: `b <= {b[3:0], d}` |
| 10 | `{cy, acc} <= acc + b + cy` |
| 11 | `acc <= {acc[6:0], acc[7]^cy} ^ b`, `cy <= acc[7]` |

**Scan chain (scan copy only).** With `scan_en = 1` the flops form one shift
register: `scan_in -> b[0..7] -> acc[0..7] -> cy -> scan_out`. A test is 17
shift clocks to load, one clock with `scan_en = 0` to capture, and 17 shift
clocks to unload.

**Injected faults.** `fault` forces one stuck-at fault in *both* copies. The
sites are in the functional logic, so the shift path keeps working.

| `fault` | Fault |
|---|---|
| 0 | none |
| 1 | carry into adder bit 4 stuck-at-0 |
| 2 | `acc[5]` next-state net stuck-at-1 |
| 3 | `b[6]` next-state net stuck-at-0 |

`match` is high while the visible outputs of the two copies agree. It stays
high in functional mode and drops when the scan copy is shifted.

Reset is synchronous and active low.

## How to test

1. Hold `rst_n` low for two clocks. Expect `uo_out = 0xA0`.
2. Functional check: apply `op`/`d` sequences with `scan_en = 0`. The scan
   copy (`uo[5:0]`) and the reference copy (`uio[5:0]`) must agree and
   `match` must stay high.
3. Chain check: set `scan_en = 1`, shift 17 bits in, then shift 17 more
   clocks and read them back on `scan_out`.
4. Scan test: load a state, apply `d` and `op` for one capture clock, unload
   and compare with the expected response.
5. Fault grading: repeat step 4 with `fault` = 1, 2, 3. A pattern detects a
   fault when its response differs from the `fault = 0` response.

`test/test.py` runs all five steps in simulation and contains a bit-accurate
Python model that produces the expected responses for a chip tester.

## External hardware

None. A microcontroller or the Tiny Tapeout demo board (RP2040) drives the
pins.

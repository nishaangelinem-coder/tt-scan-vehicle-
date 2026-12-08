# Demo-board tester

MicroPython script that tests the fabricated chip on the Tiny Tapeout demo
board and records how each scan pattern behaves against the injected faults.

| File | Purpose |
|---|---|
| `scan_tester.py` | The tester. Runs on the demo board's RP2040, or on a PC against a simulated chip |
| `scan_model.py` | Bit-accurate model of the circuit and the pattern generator |
| `fake_board.py` | Simulated chip, for running the tester without hardware (PC only) |

## Run on the demo board

Needs the demo board with its stock Tiny Tapeout MicroPython firmware, and
`mpremote` on the PC (`pip install mpremote`).

```bash
mpremote cp scan_model.py scan_tester.py :
```

```bash
mpremote exec "import scan_tester; scan_tester.run()"
```

To keep one record per pattern on the board, then copy it to the PC:

```bash
mpremote exec "import scan_tester; scan_tester.run('scan_results.csv')"
```

```bash
mpremote cp :scan_results.csv .
```

The script selects the project, takes control of the pins, drives the clock
one pulse at a time and leaves the chip fault-free when it ends.

## Run without hardware

```bash
python3 scan_tester.py
```

## Tests

| Test | What it checks |
|---|---|
| reset | Pin values after reset |
| functional | 2000 random cycles: scan copy, reference copy and model agree |
| scan chain | 24 patterns shifted in and read back |
| scan capture | 300 load-capture-unload patterns on the fault-free circuit |
| fault 1–3 by scan | 200 random scan patterns per injected fault: how many detect it, against the model's prediction |
| fault 1–3 functional | 500 functional cycles per fault: the cycle at which the pins first differ, against the model's prediction |

A test passes when the chip agrees with the model on every pattern. Patterns
are generated from fixed seeds, so every chip sees the same set.

## CSV columns

`test, fault, index, state_in, d, op, expected_fault_free, expected_faulty, observed`

For scan tests the three response columns are the 17-bit captured state
`{cy, acc, b}`. For `fault_func` rows they are the six output pins
`{zero, cy, out}` and `state_in` is empty.

## How the script was checked

The cocotb test `test_demo_board_tester_sequence` runs this tester on the
simulated chip, records every pin write, clock and read, and replays the
sequence against the Verilog design. All reads match. The board access layer
(`DemoBoardIO`) is written against the firmware's documented API and has not
been run on a physical board.

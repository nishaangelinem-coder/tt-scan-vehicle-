![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg) ![](../../workflows/fpga/badge.svg)

# Scan-test vehicle for Tiny Tapeout

A 1x1-tile Tiny Tapeout design for studying design-for-test on open-source
silicon. It holds two copies of one 17-flop accumulator datapath, one with a
muxed-D scan chain and one without, and three selectable stuck-at faults for
grading test patterns on the fabricated chip.

- [Read the documentation for project](docs/info.md): pinout, operation and test procedure
- `src/project.v`: top module `tt_um_nishaangeline_scan_vehicle`
- `src/cut_core.v`: circuit under test; the `SCAN` parameter selects scan or plain flops
- `test/test.py`: cocotb tests and a bit-accurate Python reference model

Run the simulation with `make` in `test/` (Icarus Verilog and cocotb, see
`test/requirements.txt`).



## Set up your Verilog project

1. Add your Verilog files to the `src` folder.
2. Edit the [info.yaml](info.yaml) and update information about your project, paying special attention to the `source_files` and `top_module` properties. If you are upgrading an existing Tiny Tapeout project, check out our [online info.yaml migration tool](https://tinytapeout.github.io/tt-yaml-upgrade-tool/).
3. Edit [docs/info.md](docs/info.md) and add a description of your project.
4. Adapt the testbench to your design. See [test/README.md](test/README.md) for more information.

The GitHub action will automatically build the ASIC files using [LibreLane](https://www.zerotoasiccourse.com/terminology/librelane/).

## Enable GitHub actions to build the results page

- [Enabling GitHub Pages](https://tinytapeout.com/faq/#my-github-action-is-failing-on-the-pages-part)



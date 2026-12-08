/*
 * Tiny Tapeout scan-test vehicle.
 *
 * Two copies of the same circuit share every functional input:
 *   u_scan : built with a muxed-D scan chain
 *   u_ref  : built without scan (reference)
 * Both take the same injected-fault select, so a pattern set can be graded
 * on silicon against known stuck-at faults, through scan and functionally.
 *
 * ui_in [3:0] d          uo_out[3:0] out   (scan copy)
 * ui_in [5:4] op         uo_out[4]   cy    (scan copy)
 * ui_in [6]   scan_en    uo_out[5]   zero  (scan copy)
 * ui_in [7]   scan_in    uo_out[6]   scan_out
 *                        uo_out[7]   match (scan copy == reference copy)
 * uio   [3:0] out  (reference copy, output)
 * uio   [4]   cy   (reference copy, output)
 * uio   [5]   zero (reference copy, output)
 * uio   [7:6] fault select (input)
 */
`default_nettype none

module tt_um_nishaangeline_scan_vehicle (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);
    wire [3:0] d       = ui_in[3:0];
    wire [1:0] op      = ui_in[5:4];
    wire       scan_en = ui_in[6];
    wire       scan_in = ui_in[7];
    wire [1:0] fault   = uio_in[7:6];

    wire [3:0] s_out, r_out;
    wire       s_cy, s_zero, s_so;
    wire       r_cy, r_zero, r_so;

    cut_core #(.SCAN(1)) u_scan (
        .clk(clk), .rst_n(rst_n), .d(d), .op(op),
        .scan_en(scan_en), .scan_in(scan_in), .fault(fault),
        .out(s_out), .cy(s_cy), .zero(s_zero), .scan_out(s_so)
    );

    cut_core #(.SCAN(0)) u_ref (
        .clk(clk), .rst_n(rst_n), .d(d), .op(op),
        .scan_en(1'b0), .scan_in(1'b0), .fault(fault),
        .out(r_out), .cy(r_cy), .zero(r_zero), .scan_out(r_so)
    );

    wire match = ({s_out, s_cy, s_zero} == {r_out, r_cy, r_zero});

    assign uo_out  = {match, s_so, s_zero, s_cy, s_out};
    assign uio_out = {2'b00, r_zero, r_cy, r_out};
    assign uio_oe  = 8'b0011_1111;

    wire _unused = &{ena, uio_in[5:0], r_so, 1'b0};
endmodule

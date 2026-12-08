/*
 * cut_core - circuit under test for the scan-test vehicle.
 *
 * A 17-flop accumulator datapath: 8-bit operand register b, 8-bit
 * accumulator acc and a carry flag. Only a compacted 4-bit view of acc is
 * visible on the outputs, so the block is deliberately hard to test
 * functionally and easy to test through scan.
 *
 * SCAN = 1 builds every flop as a muxed-D scan flop on one chain:
 *   scan_in -> b[0..7] -> acc[0..7] -> cy -> scan_out
 * SCAN = 0 builds the same logic with plain flops (reference copy).
 *
 * fault selects one injected stuck-at fault (0 = fault-free). The fault
 * sites sit in the functional logic, upstream of the scan mux, so the
 * shift path stays intact:
 *   1 : carry into adder bit 4 stuck-at-0
 *   2 : acc[5] next-state net stuck-at-1
 *   3 : b[6]  next-state net stuck-at-0
 *
 * op: 00 hold | 01 load nibble into b | 10 acc += b + cy | 11 rotate-xor
 */
`default_nettype none

module full_adder_cell (
    input  wire a,
    input  wire b,
    input  wire cin,
    output wire sum,
    output wire cout
);
    assign sum  = a ^ b ^ cin;
    assign cout = (a & b) | (b & cin) | (a & cin);
endmodule

module cut_core #(
    parameter SCAN = 1
) (
    input  wire       clk,
    input  wire       rst_n,
    input  wire [3:0] d,
    input  wire [1:0] op,
    input  wire       scan_en,
    input  wire       scan_in,
    input  wire [1:0] fault,
    output wire [3:0] out,
    output wire       cy,
    output wire       zero,
    output wire       scan_out
);
    reg  [16:0] q;                 // {cy, acc[7:0], b[7:0]}
    wire [7:0]  b   = q[7:0];
    wire [7:0]  acc = q[15:8];
    wire        cyq = q[16];

    wire f1 = (fault == 2'd1);
    wire f2 = (fault == 2'd2);
    wire f3 = (fault == 2'd3);

    // 8-bit ripple-carry adder built from full-adder cells
    wire [8:0] c_raw;
    wire [8:0] c;
    wire [7:0] sum;
    assign c_raw[0] = cyq;
    genvar i;
    generate
        for (i = 0; i < 8; i = i + 1) begin : g_add
            full_adder_cell fa (
                .a(acc[i]), .b(b[i]), .cin(c[i]),
                .sum(sum[i]), .cout(c_raw[i+1])
            );
        end
        for (i = 0; i < 9; i = i + 1) begin : g_carry
            if (i == 4) begin : g_fault
                assign c[i] = c_raw[i] & ~f1;      // fault 1 site
            end else begin : g_plain
                assign c[i] = c_raw[i];
            end
        end
    endgenerate

    reg [7:0] b_n, acc_n;
    reg       cy_n;
    always @(*) begin
        b_n   = b;
        acc_n = acc;
        cy_n  = cyq;
        case (op)
            2'b01: b_n = {b[3:0], d};
            2'b10: begin acc_n = sum; cy_n = c[8]; end
            2'b11: begin acc_n = {acc[6:0], acc[7] ^ cyq} ^ b; cy_n = acc[7]; end
            default: ;
        endcase
    end

    wire [7:0] acc_nf = acc_n | {2'b00, f2, 5'b00000};        // fault 2 site
    wire [7:0] b_nf   = b_n & ~{1'b0, f3, 6'b000000};         // fault 3 site

    wire [16:0] func_d  = {cy_n, acc_nf, b_nf};
    wire [16:0] shift_d = {q[15:0], scan_in};
    wire [16:0] flop_d  = (SCAN != 0 && scan_en) ? shift_d : func_d;

    always @(posedge clk) begin
        if (!rst_n) q <= 17'd0;
        else        q <= flop_d;
    end

    assign out      = acc[7:4] ^ acc[3:0];
    assign cy       = cyq;
    assign zero     = ~|acc;
    assign scan_out = (SCAN != 0) ? q[16] : 1'b0;
endmodule

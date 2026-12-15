// Known-failing (signature missing / behavior fail) regression fixture.
//
// A syntactically valid processorci_top that comes out of reset but never
// drives the bus (all outputs held low). The simulation runs to completion,
// but the expected signature write to address 0x3C with data 0x5 never
// happens, so _parse_signature finds nothing and
// validate_wrapper_simulation reports status "signature_missing" at stage
// "signature".
//
// This is a genuine behavior failure: the design is structurally correct and
// simulates, but it does not perform the expected behavior.

module processorci_top (
    input  logic        sys_clk,
    input  logic        rst_n,

    output logic        core_cyc,
    output logic        core_stb,
    output logic        core_we,
    output logic [3:0]  core_sel,
    output logic [31:0] core_addr,
    output logic [31:0] core_data_out,
    input  logic [31:0] core_data_in,
    input  logic        core_ack
);

    // Idle forever: never assert a bus cycle, so the signature is never
    // produced. (core_data_in is intentionally unused; the harness drives it.)
    assign core_cyc     = 1'b0;
    assign core_stb     = 1'b0;
    assign core_we      = 1'b0;
    assign core_sel     = 4'b0000;
    assign core_addr    = 32'd0;
    assign core_data_out = 32'd0;

endmodule

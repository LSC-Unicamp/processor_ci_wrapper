// Known-failing (compile error) regression fixture.
//
// Deliberately invalid SystemVerilog: the module header is never closed and
// the body contains an unterminated construct, so Verilator fails during
// compilation. validate_wrapper_simulation should report status
// "compile_error" at stage "compile".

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

    // Deliberately missing closing paren/semicolon and module endkeyword.

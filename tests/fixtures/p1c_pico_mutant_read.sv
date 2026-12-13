// Test-only exact port bridge to PicoRV32's source-provided Wishbone adapter.
// The selected flat config names picorv32, so this does not qualify generated
// production wrapper selection or an inferred bus mapping.
module processorci_top (
    input logic sys_clk,
    input logic rst_n,
    output logic core_cyc,
    output logic core_stb,
    output logic core_we,
    output logic [3:0] core_sel,
    output logic [31:0] core_addr,
    output logic [31:0] core_data_out,
    input logic [31:0] core_data_in,
    input logic core_ack
);
    logic trap;
    logic mem_instr;
    logic [31:0] core_data_mutated;
    assign core_data_mutated = core_data_in ^
        ((!core_we && core_addr == 32'h00000100) ? 32'h00000001 : 32'h00000000);
    picorv32_wb u_core (
        .wb_clk_i(sys_clk),
        .wb_rst_i(~rst_n),
        .wbm_adr_o(core_addr),
        .wbm_dat_o(core_data_out),
        .wbm_dat_i(core_data_mutated),
        .wbm_we_o(core_we),
        .wbm_sel_o(core_sel),
        .wbm_stb_o(core_stb),
        .wbm_ack_i(core_ack),
        .wbm_cyc_o(core_cyc),
        .trap(trap),
        .mem_instr(mem_instr),
        .pcpi_wr(1'b0),
        .pcpi_rd(32'b0),
        .pcpi_wait(1'b0),
        .pcpi_ready(1'b0),
        .irq(32'b0)
    );
endmodule

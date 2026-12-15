// Synthetic memory: never asserts ack.
//
// Used with processorci_top_noack to produce cyc && stb without ack, so the
// bus tracer must emit no BUS events.

module Memory #(
    parameter MEMORY_FILE = "",
    parameter MEMORY_SIZE = 4096,
    parameter DATA_WIDTH = 32
)(
    input  logic        clk,

    input  logic        cyc_i,
    input  logic        stb_i,
    input  logic        we_i,
    input  logic [DATA_WIDTH/8-1:0] sel_i,

    input  logic [31:0] addr_i,
    input  logic [DATA_WIDTH-1:0] data_i,
    output logic [DATA_WIDTH-1:0] data_o,

    output logic        ack_o
);

    assign data_o = '0;
    // Never acknowledge: cyc && stb may be high but ack stays low.
    assign ack_o = 1'b0;

endmodule

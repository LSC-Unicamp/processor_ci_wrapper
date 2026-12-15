// Synthetic memory: delayed ack.
//
// Asserts ack only after two cycles of cyc_i && stb_i, so the processor holds
// the request until ack arrives. Used with processorci_top_delayedack to
// verify the tracer emits exactly one BUS event at the accepting posedge and
// none while ack is low.
//
// This fixture is explicitly synthetic: it exercises trace instrumentation,
// not protocol compliance.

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

    logic [3:0] delay_cnt;

    assign data_o = '0;

    always_ff @(posedge clk) begin
        if (cyc_i && stb_i)
            delay_cnt <= delay_cnt + 4'd1;
        else
            delay_cnt <= 4'd0;
    end

    // ack stays low for the first two cycles of a request, then goes high.
    assign ack_o = (delay_cnt >= 4'd2) && cyc_i && stb_i;

endmodule

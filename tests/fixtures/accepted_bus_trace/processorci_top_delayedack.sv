// Synthetic fixture: delayed ACK.
//
// Minimal processorci_top that drives a single Wishbone-style write of
// 0x00000007 to address 0x00000040 after reset. The paired memory asserts ack
// only after a couple of cycles, so the processor holds cyc && stb high until
// ack arrives, then transitions to DONE on the accepting posedge.
//
// This fixture is used to verify that soc_main.cpp emits exactly one BUS event
// for the accepted request, sampled at the accepting posedge using pre-edge
// values (so the request is captured even though the FSM leaves WRITE on the
// same edge that ack arrives).
//
// This fixture is explicitly synthetic: it exercises trace instrumentation,
// not protocol compliance.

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

    typedef enum logic [1:0] {IDLE, WRITE, DONE} state_t;
    state_t state, next_state;

    // State register
    always_ff @(posedge sys_clk or negedge rst_n) begin
        if (!rst_n)
            state <= IDLE;
        else
            state <= next_state;
    end

    // Combinational outputs and next-state logic
    always_comb begin
        next_state   = state;
        core_cyc     = 1'b0;
        core_stb     = 1'b0;
        core_we      = 1'b0;
        core_sel     = 4'b0000;
        core_addr    = 32'd0;
        core_data_out = 32'd0;

        unique case (state)
            IDLE: begin
                if (rst_n)
                    next_state = WRITE;
            end

            WRITE: begin
                core_cyc     = 1'b1;
                core_stb     = 1'b1;
                core_we      = 1'b1;
                core_sel     = 4'b1111;
                core_addr    = 32'h0000_0040;
                core_data_out = 32'h0000_0007;
                if (core_ack)
                    next_state = DONE;
            end

            DONE: begin
                // Hold the bus idle after the accepted write.
            end
        endcase
    end

endmodule

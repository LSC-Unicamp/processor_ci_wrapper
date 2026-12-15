// Synthetic fixture: back-to-back accepted writes.
//
// Minimal processorci_top that performs two consecutive Wishbone-style writes
// with no idle cycle between them: 0x00000005 to 0x0000003C (sel=1111),
// immediately followed by 0x00000009 to 0x00000044 (sel=0011). The memory
// asserts ack combinationally (ack = cyc && stb), so each write is accepted on
// the posedge where it is presented.
//
// This fixture is used to verify that soc_main.cpp emits exactly one BUS event
// per accepted request across a next-state switch (WRITE1 -> WRITE2), catching
// both requests even though the FSM changes address on the accepting edge.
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

    typedef enum logic [2:0] {IDLE, WRITE1, WRITE2, DONE} state_t;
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
                    next_state = WRITE1;
            end

            WRITE1: begin
                core_cyc     = 1'b1;
                core_stb     = 1'b1;
                core_we      = 1'b1;
                core_sel     = 4'b1111;
                core_addr    = 32'h0000_003C;
                core_data_out = 32'h0000_0005;
                if (core_ack)
                    next_state = WRITE2;
            end

            WRITE2: begin
                core_cyc     = 1'b1;
                core_stb     = 1'b1;
                core_we      = 1'b1;
                core_sel     = 4'b0011;
                core_addr    = 32'h0000_0044;
                core_data_out = 32'h0000_0009;
                if (core_ack)
                    next_state = DONE;
            end

            DONE: begin
                // Hold the bus idle after the accepted writes.
            end
        endcase
    end

endmodule

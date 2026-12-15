// Synthetic fixture: cyc && stb without ack.
//
// Minimal processorci_top that drives cyc && stb for a few cycles after reset,
// but the paired memory never asserts ack (ack_o = 0). This verifies that
// soc_main.cpp emits NO BUS event for cyc && stb without ack.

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

    typedef enum logic [1:0] {IDLE, NOACK, DONE} state_t;
    state_t state, next_state;
    logic [3:0] hold;

    // State register
    always_ff @(posedge sys_clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= IDLE;
            hold  <= 4'd0;
        end else begin
            state <= next_state;
            if (state == NOACK)
                hold <= hold + 4'd1;
            else
                hold <= 4'd0;
        end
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
                    next_state = NOACK;
            end

            NOACK: begin
                core_cyc     = 1'b1;
                core_stb     = 1'b1;
                core_we      = 1'b1;
                core_sel     = 4'b1111;
                core_addr    = 32'h0000_003C;
                core_data_out = 32'h0000_0005;
                if (hold >= 4'd3)
                    next_state = DONE;
            end

            DONE: begin
                // Hold the bus idle; no ack ever arrives.
            end
        endcase
    end

endmodule

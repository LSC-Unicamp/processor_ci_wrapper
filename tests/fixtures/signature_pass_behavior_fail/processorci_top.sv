// Signature-pass-but-behavior-fail regression fixture.
//
// This processorci_top writes to the TARGET_ADDR (0x3C) after reset, but with
// the WRONG data (0x00000009 instead of the expected 0x00000005). The
// verification harness prints the write as `0x0000003C,0x00000009,<cycle>`.
//
// A naive "signature-only" certification that scans output for the address
// 0x3C would report this as passing. The real validation logic,
// `_parse_signature`, requires BOTH the address (0x3C) AND the data (0x5) to
// match EXPECTED_SIGNATURE, so it returns False and
// validate_wrapper_simulation reports status "signature_missing" at stage
// "signature".
//
// This fixture exists to guard against regressions where a wrapper appears to
// pass a superficial signature scan but fails the actual validation.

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

    always_ff @(posedge sys_clk or negedge rst_n) begin
        if (!rst_n)
            state <= IDLE;
        else
            state <= next_state;
    end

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
                // NOTE: address matches the target (0x3C), but the data is
                // deliberately wrong (0x9 instead of the expected 0x5).
                core_cyc     = 1'b1;
                core_stb     = 1'b1;
                core_we      = 1'b1;
                core_sel     = 4'b1111;
                core_addr    = 32'h0000_003C;
                core_data_out = 32'h0000_0009;
                next_state   = DONE;
            end

            DONE: begin
                // Hold idle after the (incorrect) write.
            end
        endcase
    end

endmodule

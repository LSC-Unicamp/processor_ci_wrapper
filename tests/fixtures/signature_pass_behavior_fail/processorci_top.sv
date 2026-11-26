// Signature-pass-but-behavior-fail regression fixture.
//
// This processorci_top writes the EXPECTED signature (addr 0x3C, data 0x5) to
// the TARGET_ADDR after reset, so _parse_signature recognizes the expected
// signature `(0x3C, 0x5)` and reports signature_found=True. It ALSO performs an
// additional WRONG/unexpected bus transaction (a second write to addr 0x3C with
// the wrong data 0x00000009), so the design exhibits a behavior fault that no
// real expected-transaction oracle exists to check.
//
// Under the current validator, any signature success is reported as smoke-only
// (`pass`, smoke_only=True): trace-level consistency (ordered cycles +
// end-of-sim marker) is not protocol validation, and there is no expected
// address/data oracle that would turn the wrong transaction into a behavioral
// fail. Hence this fixture is behavior-unqualified: the signature passes, but
// the additional wrong transaction means the behavior must not be trusted, and
// no behavioral pass/failure is asserted.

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

    typedef enum logic [1:0] {IDLE, WRITE_SIG, WRITE_WRONG, DONE} state_t;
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
                    next_state = WRITE_SIG;
            end

            // Emit the EXPECTED signature: addr 0x3C, data 0x5.
            WRITE_SIG: begin
                core_cyc     = 1'b1;
                core_stb     = 1'b1;
                core_we      = 1'b1;
                core_sel     = 4'b1111;
                core_addr    = 32'h0000_003C;
                core_data_out = 32'h0000_0005;
                next_state   = WRITE_WRONG;
            end

            // Additional WRONG/unexpected bus transaction: addr 0x3C, data 0x9
            // (wrong data at the target address). No behavioral oracle checks
            // this, so it is behavior-unqualified.
            WRITE_WRONG: begin
                core_cyc     = 1'b1;
                core_stb     = 1'b1;
                core_we      = 1'b1;
                core_sel     = 4'b1111;
                core_addr    = 32'h0000_003C;
                core_data_out = 32'h0000_0009;
                next_state   = DONE;
            end

            DONE: begin
                // Hold idle after the signature-producing write plus the wrong
                // transaction.
            end
        endcase
    end

endmodule

// Synthetic non-ISA bus-master state machine for the bounded response-driven
// ALU/data-path workload (WRAP-01 / M1). See README.md in this directory for
// the synthetic origin and the full limitation list. This is NOT a RISC-V core
// and implements no ISA arithmetic instruction: it is an explicit hand-written
// bus master whose 32-bit sum is computed from two returned memory operand
// words captured on their actual ACK responses.
//
// Simple non-pipelined classic Wishbone master: explicit asynchronous
// active-low reset, one outstanding request, every request holds cyc/stb and
// all request fields stable until ACK. With the internal Memory combinational
// (zero-delay) responder each single beat is accepted on the first posedge
// after presentation, so the six transfers complete at cycles 12, 14, 16, 18,
// 20 and 22 of the harness loop. All traffic uses the data_mem port; the core
// port stays idle for the whole run.
//
// ALU/data-path plan (byte addresses, sel = 4'hF full word):
//   cycle 12: data_mem word read at 0x20. The returned word is operand A; it
//             is captured into a 32-bit register at the ACK edge.
//   cycle 14: data_mem word read at 0x24. The returned word is operand B; it
//             is captured into a 32-bit register at the ACK edge.
//   cycle 16: data_mem write 0x28 <- A + B. The written value is the 32-bit
//             sum expression of the two captured response registers (7 + 11 =
//             18 in the pinned images); it is not a pinned constant.
//   cycle 18: data_mem readback of 0x28. The response must return the
//             computed sum, not the preloaded sentinel word at 0x28.
//   cycle 20: accepted data_mem signature write 0x3C <- 5 (legacy harness
//             signature; the fixture itself prints nothing).
//   cycle 22: accepted data_mem final tohost write 0xFC <- 0xC0DEF00D, then
//             idle.
//
// `ifdef INJECT_WRONG_ALU changes ONLY the arithmetic: the sum expression adds
// one, so the computed write at cycle 16 carries 19 instead of 18 and the
// cycle-18 readback shows 19. The operand reads, addresses, sel, handshake,
// signature write and tohost write are unchanged, so the same real legacy
// signature is reached. There is no self-printed signature-looking line and no
// direct memory mutation outside the accepted bus writes below.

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
    input  logic        core_ack,

    output logic        data_mem_cyc,
    output logic        data_mem_stb,
    output logic        data_mem_we,
    output logic [3:0]  data_mem_sel,
    output logic [31:0] data_mem_addr,
    output logic [31:0] data_mem_data_out,
    input  logic [31:0] data_mem_data_in,
    input  logic        data_mem_ack
);
    typedef enum logic [2:0] {
        IDLE, READ_A, READ_B, WRITE_RESULT, READ_RESULT, SIGNATURE, TOHOST, DONE
    } state_t;
    state_t state, next_state;

    // Operand registers captured from the ACTUAL ACK responses at 0x20 and
    // 0x24. Only the response words drive these registers; there is no
    // constant-operand path.
    logic [31:0] a_q;
    logic [31:0] b_q;

    // 32-bit ALU datapath: the sum is the arithmetic expression of the two
    // captured operand registers. `ifdef INJECT_WRONG_ALU changes ONLY this
    // arithmetic (+1); operand capture, addresses, sel and handshake are
    // identical in both variants.
    logic [31:0] alu_sum;
`ifdef INJECT_WRONG_ALU
    assign alu_sum = a_q + b_q + 32'd1;
`else
    assign alu_sum = a_q + b_q;
`endif

    // State register and operand capture, reset active low. Each operand is
    // captured at the ACK edge of its own read (single driver).
    always_ff @(posedge sys_clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= IDLE;
            a_q <= 32'b0;
            b_q <= 32'b0;
        end else begin
            state <= next_state;
            if (state == READ_A && data_mem_ack)
                a_q <= data_mem_data_in;
            if (state == READ_B && data_mem_ack)
                b_q <= data_mem_data_in;
        end
    end

    // Combinational outputs and next-state logic. Requests are held stable
    // until their ACK; each state presents at most one beat.
    always_comb begin
        next_state = state;
        core_cyc = 1'b0;
        core_stb = 1'b0;
        core_we = 1'b0;
        core_sel = 4'b0;
        core_addr = 32'b0;
        core_data_out = 32'b0;
        data_mem_cyc = 1'b0;
        data_mem_stb = 1'b0;
        data_mem_we = 1'b0;
        data_mem_sel = 4'b0;
        data_mem_addr = 32'b0;
        data_mem_data_out = 32'b0;

        unique case (state)
            IDLE: begin
                if (rst_n)
                    next_state = READ_A;
            end

            READ_A: begin
                // Cycle 12: full-word read of operand A at byte 0x20. The
                // returned word is captured into a_q at this beat's ACK edge.
                data_mem_cyc = 1'b1;
                data_mem_stb = 1'b1;
                data_mem_sel = 4'hF;
                data_mem_addr = 32'h0000_0020;
                if (data_mem_ack)
                    next_state = READ_B;
            end

            READ_B: begin
                // Cycle 14: full-word read of operand B at byte 0x24. The
                // returned word is captured into b_q at this beat's ACK edge.
                data_mem_cyc = 1'b1;
                data_mem_stb = 1'b1;
                data_mem_sel = 4'hF;
                data_mem_addr = 32'h0000_0024;
                if (data_mem_ack)
                    next_state = WRITE_RESULT;
            end

            WRITE_RESULT: begin
                // Cycle 16: accepted data_mem write of the computed sum to
                // byte 0x28. alu_sum derives only from the stable captured
                // operand registers, so the write data is stable until ACK.
                data_mem_cyc = 1'b1;
                data_mem_stb = 1'b1;
                data_mem_we = 1'b1;
                data_mem_sel = 4'hF;
                data_mem_addr = 32'h0000_0028;
                data_mem_data_out = alu_sum;
                if (data_mem_ack)
                    next_state = READ_RESULT;
            end

            READ_RESULT: begin
                // Cycle 18: full readback of byte 0x28. The returned word is
                // evidence for the oracle that the computed write landed; the
                // workload does not branch on it and stays bounded.
                data_mem_cyc = 1'b1;
                data_mem_stb = 1'b1;
                data_mem_sel = 4'hF;
                data_mem_addr = 32'h0000_0028;
                if (data_mem_ack)
                    next_state = SIGNATURE;
            end

            SIGNATURE: begin
                // Cycle 20: accepted data_mem signature write 0x3C <- 5. The
                // split harness selects data_mem for the legacy BUS output,
                // so this real accepted write is the legacy signature.
                data_mem_cyc = 1'b1;
                data_mem_stb = 1'b1;
                data_mem_we = 1'b1;
                data_mem_sel = 4'hF;
                data_mem_addr = 32'h0000_003C;
                data_mem_data_out = 32'h5;
                if (data_mem_ack)
                    next_state = TOHOST;
            end

            TOHOST: begin
                // Cycle 22: accepted data_mem final tohost write.
                data_mem_cyc = 1'b1;
                data_mem_stb = 1'b1;
                data_mem_we = 1'b1;
                data_mem_sel = 4'hF;
                data_mem_addr = 32'h0000_00FC;
                data_mem_data_out = 32'hC0DEF00D;
                if (data_mem_ack)
                    next_state = DONE;
            end

            DONE: begin
                // Idle: no further requests.
            end
        endcase
    end
endmodule

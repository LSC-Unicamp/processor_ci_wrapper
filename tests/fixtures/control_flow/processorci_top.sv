// Synthetic non-ISA bus-master state machine for the bounded branch/jump
// response-aware workload (WRAP-01 / M1). See README.md in this directory
// for the synthetic origin and the full limitation list. This is NOT a RISC-V
// core and implements no ISA branch/jump instruction: it is an explicit
// hand-written bus master whose control flow is chosen by returned memory
// words.
//
// Simple non-pipelined classic Wishbone master: explicit asynchronous
// active-low reset, one outstanding request, every request holds cyc/stb and
// all request fields stable until ACK. With the internal Memory combinational
// (zero-delay) responder each single beat is accepted on the first posedge
// after presentation, so the five transfers complete at cycles 12, 14, 16,
// 18 and 20 of the harness loop. All traffic uses the data_mem port; the
// core port stays idle for the whole run.
//
// Control-flow plan (byte addresses, sel = 4'hF full word):
//   cycle 12: data_mem word read at 0x20. The returned condition word's bit
//             0 selects the branch: 1 -> taken path through 0x40, 0 ->
//             fallback path through 0x24.
//   cycle 14: data_mem word read at the selected path address (0x40 taken,
//             0x24 fallback). The returned word is the explicit jump target.
//   cycle 16: data_mem word read at the jump target supplied by cycle 14.
//   cycle 18: accepted data_mem signature write 0x3C <- 5 (legacy harness
//             signature; the fixture itself prints nothing).
//   cycle 20: accepted data_mem final tohost write 0xFC <- 0xC0DEF00D,
//             then idle.
//
// `ifdef INJECT_WRONG_BRANCH changes ONLY the branch decision (it inverts
// the taken/fallback selection computed from the SAME first response), so
// the negative run reads the fallback 0x24 at cycle 14 instead of the taken
// 0x40. The jump target word, target read, signature write and tohost write
// are unchanged, so the same real legacy signature is reached. There is no
// self-printed signature-looking line and no direct memory mutation outside
// the accepted bus writes below.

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
        IDLE, READ_COND, READ_TAKEN, READ_FALLBACK,
        READ_JUMP_TARGET, SIGNATURE, TOHOST, DONE
    } state_t;
    state_t state, next_state;

    // Jump target captured from the cycle-14 response word. Only the response
    // word drives this register; there is no constant target path.
    logic [31:0] jump_target_q;

    // State register and jump-target capture, reset active low. The target
    // is captured at the ACK edge of the cycle-14 read (single driver).
    always_ff @(posedge sys_clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= IDLE;
            jump_target_q <= 32'b0;
        end else begin
            state <= next_state;
            if ((state == READ_TAKEN || state == READ_FALLBACK)
                && data_mem_ack)
                jump_target_q <= data_mem_data_in;
        end
    end

    // Branch decision computed from the returned first-response word: bit 0
    // selects taken (path 0x40) versus fallback (path 0x24). The negative
    // mutation inverts ONLY this decision; the image, addresses and all other
    // behavior are identical, so the same first response yields the opposite
    // path.
    logic branch_taken;
`ifdef INJECT_WRONG_BRANCH
    assign branch_taken = ~data_mem_data_in[0];
`else
    assign branch_taken = data_mem_data_in[0];
`endif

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
                    next_state = READ_COND;
            end

            READ_COND: begin
                // Cycle 12: full-word read of the condition word at byte
                // 0x20. Its returned bit 0 selects the branch path.
                data_mem_cyc = 1'b1;
                data_mem_stb = 1'b1;
                data_mem_sel = 4'hF;
                data_mem_addr = 32'h0000_0020;
                if (data_mem_ack)
                    next_state = branch_taken ? READ_TAKEN : READ_FALLBACK;
            end

            READ_TAKEN: begin
                // Cycle 14 (taken): full-word read at byte 0x40. The
                // returned word is the explicit jump target.
                data_mem_cyc = 1'b1;
                data_mem_stb = 1'b1;
                data_mem_sel = 4'hF;
                data_mem_addr = 32'h0000_0040;
                if (data_mem_ack)
                    next_state = READ_JUMP_TARGET;
            end

            READ_FALLBACK: begin
                // Cycle 14 (fallback): full-word read at byte 0x24. The
                // returned word is the explicit jump target.
                data_mem_cyc = 1'b1;
                data_mem_stb = 1'b1;
                data_mem_sel = 4'hF;
                data_mem_addr = 32'h0000_0024;
                if (data_mem_ack)
                    next_state = READ_JUMP_TARGET;
            end

            READ_JUMP_TARGET: begin
                // Cycle 16: read at the jump target captured from the
                // cycle-14 response word (0x60 in the pinned images). The
                // returned word is not used for further control flow; the
                // workload is bounded and ends after the two writes below.
                data_mem_cyc = 1'b1;
                data_mem_stb = 1'b1;
                data_mem_sel = 4'hF;
                data_mem_addr = jump_target_q;
                if (data_mem_ack)
                    next_state = SIGNATURE;
            end

            SIGNATURE: begin
                // Cycle 18: accepted data_mem signature write 0x3C <- 5. The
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
                // Cycle 20: accepted data_mem final tohost write.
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

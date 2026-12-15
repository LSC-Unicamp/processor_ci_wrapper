// Synthetic split bus-master state machine for the bounded final-memory-state
// workload (WRAP-01 / M1). See README.md in this directory for the synthetic
// origin and the full limitation list.
//
// Simple non-pipelined classic Wishbone master: explicit asynchronous
// active-low reset, one outstanding request per port, every request holds
// cyc/stb and all request fields stable until ACK, no extra bubbles needed.
// With the internal Memory combinational (zero-delay) responder each single
// beat is accepted on the first posedge after presentation, so the five
// transfers complete at cycles 12, 14, 16, 18 and 20 of the harness loop.
//
// Transfer plan (byte addresses, sel = 4'hF full word):
//   cycle 12: simultaneous core and data_mem word reads at 0x20 from the
//             distinct images (core word 0xA1B2C3D4, data word 0x11223344)
//   cycle 14: data_mem full write 0x24 <- 0xDEADBEEF
//   cycle 16: data_mem full readback of 0x24
//   cycle 18: accepted data_mem signature write 0x3C <- 5 (legacy harness
//             signature; the fixture itself prints nothing)
//   cycle 20: accepted data_mem final tohost write 0xFC <- 0xC0DEF00D,
//             then idle
//
// `ifdef INJECT_WRONG_FINAL changes ONLY the cycle-14 data write payload to
// 0xDEADBE00 (negative mutation). Address, handshake, signature write and
// tohost write are unchanged, so the same real legacy signature is reached.
// There is no self-printed signature-looking line and no direct memory
// mutation outside the accepted bus writes below.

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
        IDLE, READ_BOTH, WRITE_DATA, READBACK, SIGNATURE, TOHOST, DONE
    } state_t;
    state_t state, next_state;

    // Payload of the cycle-14 data write. The negative mutation changes only
    // this payload, never the address, sel, or handshake.
`ifdef INJECT_WRONG_FINAL
    localparam logic [31:0] DATA_WRITE_PAYLOAD = 32'hDEADBE00;
`else
    localparam logic [31:0] DATA_WRITE_PAYLOAD = 32'hDEADBEEF;
`endif

    // State register, reset active low.
    always_ff @(posedge sys_clk or negedge rst_n) begin
        if (!rst_n)
            state <= IDLE;
        else
            state <= next_state;
    end

    // Combinational outputs and next-state logic. Requests are held stable
    // until their ACK; each state presents at most one beat per port.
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
                    next_state = READ_BOTH;
            end

            READ_BOTH: begin
                // Cycle 12: simultaneous full-word reads at byte 0x20.
                core_cyc = 1'b1;
                core_stb = 1'b1;
                core_sel = 4'hF;
                core_addr = 32'h0000_0020;
                data_mem_cyc = 1'b1;
                data_mem_stb = 1'b1;
                data_mem_sel = 4'hF;
                data_mem_addr = 32'h0000_0020;
                if (core_ack && data_mem_ack)
                    next_state = WRITE_DATA;
            end

            WRITE_DATA: begin
                // Cycle 14: data_mem full write of the payload to byte 0x24.
                data_mem_cyc = 1'b1;
                data_mem_stb = 1'b1;
                data_mem_we = 1'b1;
                data_mem_sel = 4'hF;
                data_mem_addr = 32'h0000_0024;
                data_mem_data_out = DATA_WRITE_PAYLOAD;
                if (data_mem_ack)
                    next_state = READBACK;
            end

            READBACK: begin
                // Cycle 16: data_mem full readback of byte 0x24.
                data_mem_cyc = 1'b1;
                data_mem_stb = 1'b1;
                data_mem_sel = 4'hF;
                data_mem_addr = 32'h0000_0024;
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

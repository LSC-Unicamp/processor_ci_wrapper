// Synthetic WRAP-01-T4 bus workload. This is not a processor ISA test.
// Store, read back, emit the legacy signature, then write the reserved tohost
// marker. INJECT_EXTRA adds one wrong accepted write after the signature.
// TEST_MASKED_STORE inserts a partial overwrite before readback.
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
    typedef enum logic [2:0] {
        IDLE, STORE, LOAD, SIGNATURE, EXTRA, TOHOST, DONE, MASKED_STORE
    } state_t;
    state_t state, next_state;

    always_ff @(posedge sys_clk or negedge rst_n) begin
        if (!rst_n)
            state <= IDLE;
        else
            state <= next_state;
    end

    always_comb begin
        next_state = state;
        core_cyc = 1'b0;
        core_stb = 1'b0;
        core_we = 1'b0;
        core_sel = 4'b0000;
        core_addr = 32'd0;
        core_data_out = 32'd0;

        unique case (state)
            IDLE: if (rst_n) next_state = STORE;
            STORE: begin
                core_cyc = 1'b1;
                core_stb = 1'b1;
                core_we = 1'b1;
                core_sel = 4'b1111;
                core_addr = 32'h0000_0020;
                core_data_out = 32'hA1B2_C3D4;
                if (core_ack) begin
`ifdef TEST_MASKED_STORE
                    next_state = MASKED_STORE;
`else
                    next_state = LOAD;
`endif
                end
            end
`ifdef TEST_MASKED_STORE
            MASKED_STORE: begin
                core_cyc = 1'b1;
                core_stb = 1'b1;
                core_we = 1'b1;
                core_sel = 4'b1010;
                core_addr = 32'h0000_0020;
                core_data_out = 32'h1122_3344;
                if (core_ack) next_state = LOAD;
            end
`endif
            LOAD: begin
                core_cyc = 1'b1;
                core_stb = 1'b1;
                core_we = 1'b0;
                core_sel = 4'b1111;
                core_addr = 32'h0000_0020;
                if (core_ack) next_state = SIGNATURE;
            end
            SIGNATURE: begin
                core_cyc = 1'b1;
                core_stb = 1'b1;
                core_we = 1'b1;
                core_sel = 4'b1111;
                core_addr = 32'h0000_003C;
                core_data_out = 32'h0000_0005;
                if (core_ack) begin
`ifdef INJECT_EXTRA
                    next_state = EXTRA;
`else
                    next_state = TOHOST;
`endif
                end
            end
            EXTRA: begin
                core_cyc = 1'b1;
                core_stb = 1'b1;
                core_we = 1'b1;
                core_sel = 4'b1111;
                core_addr = 32'h0000_0024;
                core_data_out = 32'h0000_0009;
                if (core_ack) next_state = TOHOST;
            end
            TOHOST: begin
                core_cyc = 1'b1;
                core_stb = 1'b1;
                core_we = 1'b1;
                core_sel = 4'b1111;
                core_addr = 32'h0000_00FC;
                core_data_out = 32'hC0DE_F00D;
                if (core_ack) next_state = DONE;
            end
            DONE: begin end
        endcase
    end

`ifdef STRICT_ASSERT_SENTINEL
    // WRAP-01/M1 test-gated assertion sentinel, opt-in only via
    // -DSTRICT_ASSERT_SENTINEL. With assertions enabled (strict simulation)
    // this evaluates on every positive edge while the FSM is in STORE after
    // reset (state == STORE is only reachable once reset is released). STORE
    // always drives core_addr = 32'h0000_0020, so the required value is
    // impossible by design and $fatal aborts the simulation with the sentinel
    // text. The compatibility default keeps --no-assert, under which Verilator
    // never evaluates this assertion, and with the macro absent the fixture is
    // elaborated byte-equivalently as before.
    always_ff @(posedge sys_clk) begin
        if (state == STORE) begin
            assert (core_addr == 32'hDEAD_BEEF)
                else $fatal(1, "STRICT_ASSERT_SENTINEL");
        end
    end
`endif
endmodule

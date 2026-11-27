// Synthetic fixture: split-port accepted bus trace (ENABLE_SECOND_MEMORY).
//
// Minimal processorci_top that exposes both the core bus and the data_mem
// bus. After reset it enters WRITE and presents, simultaneously, one core
// write of 0x00000005 to address 0x0000003C (sel=0xF) and one data_mem
// write of 0x00000009 to address 0x00000044 (sel=0x3). Both are held until
// core_ack && data_mem_ack, then the bus goes idle in DONE.
//
// The paired _STANDARD_MEMORY_SV asserts ack combinatorially (ack = cyc &&
// stb) for both ports, so both writes are accepted on the first WRITE posedge
// at the same cycle. This fixture is used to verify split-bus instrumentation:
// the selected ACCEPTED_EVENT is data_mem only, while WB_EDGE rows exist for
// both core and data_mem.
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

    typedef enum logic [1:0] {IDLE, WRITE, DONE} state_t;
    state_t state, next_state;

    // State register, reset active low.
    always_ff @(posedge sys_clk or negedge rst_n) begin
        if (!rst_n)
            state <= IDLE;
        else
            state <= next_state;
    end

    // Combinational outputs and next-state logic.
    always_comb begin
        next_state   = state;
        core_cyc     = 1'b0;
        core_stb     = 1'b0;
        core_we      = 1'b0;
        core_sel     = 4'b0000;
        core_addr    = 32'd0;
        core_data_out = 32'd0;
        data_mem_cyc     = 1'b0;
        data_mem_stb     = 1'b0;
        data_mem_we      = 1'b0;
        data_mem_sel     = 4'b0000;
        data_mem_addr    = 32'd0;
        data_mem_data_out = 32'd0;

        unique case (state)
            IDLE: begin
                if (rst_n)
                    next_state = WRITE;
            end

            WRITE: begin
                // Core write: addr 0x3C, sel 0xF, data 5.
                core_cyc     = 1'b1;
                core_stb     = 1'b1;
                core_we      = 1'b1;
                core_sel     = 4'b1111;
                core_addr    = 32'h0000_003C;
                core_data_out = 32'h0000_0005;

                // Data_mem write: addr 0x44, sel 0x3, data 9.
                data_mem_cyc     = 1'b1;
                data_mem_stb     = 1'b1;
                data_mem_we      = 1'b1;
                data_mem_sel     = 4'b0011;
                data_mem_addr    = 32'h0000_0044;
                data_mem_data_out = 32'h0000_0009;

                if (core_ack && data_mem_ack)
                    next_state = DONE;
            end

            DONE: begin
                // Hold the bus idle after the accepted writes.
            end
        endcase
    end

endmodule

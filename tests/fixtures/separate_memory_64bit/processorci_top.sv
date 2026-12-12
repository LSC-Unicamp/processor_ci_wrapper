// Synthetic split master: 32-bit core port and independent 64-bit data port.
module processorci_top (
    input logic sys_clk,
    input logic rst_n,
    output logic core_cyc, core_stb, core_we,
    output logic [3:0] core_sel,
    output logic [31:0] core_addr, core_data_out,
    input logic [31:0] core_data_in,
    input logic core_ack,
    output logic data_mem_cyc, data_mem_stb, data_mem_we,
    output logic [7:0] data_mem_sel,
    output logic [31:0] data_mem_addr,
    output logic [63:0] data_mem_data_out,
    input logic [63:0] data_mem_data_in,
    input logic data_mem_ack
);
    typedef enum logic [1:0] {IDLE, READ_BOTH, SIGNATURE, DONE} state_t;
    state_t state, next_state;

    always_ff @(posedge sys_clk or negedge rst_n) begin
        if (!rst_n) state <= IDLE;
        else state <= next_state;
    end

    always_comb begin
        next_state = state;
        core_cyc = 0; core_stb = 0; core_we = 0;
        core_sel = 0; core_addr = 0; core_data_out = 0;
        data_mem_cyc = 0; data_mem_stb = 0; data_mem_we = 0;
        data_mem_sel = 0; data_mem_addr = 0; data_mem_data_out = 0;
        case (state)
            IDLE: if (rst_n) next_state = READ_BOTH;
            READ_BOTH: begin
                core_cyc = 1; core_stb = 1;
                core_sel = 4'hF; core_addr = 32'h20;
                data_mem_cyc = 1; data_mem_stb = 1;
                data_mem_sel = 8'hFF; data_mem_addr = 32'h20;
                if (core_ack && data_mem_ack &&
                    core_data_in == 32'hA1B2C3D4 &&
                    data_mem_data_in == 64'h5566778811223344)
                    next_state = SIGNATURE;
            end
            SIGNATURE: begin
                core_cyc = 1; core_stb = 1; core_we = 1;
                core_sel = 4'hF; core_addr = 32'h3C;
                core_data_out = 32'h5;
                data_mem_cyc = 1; data_mem_stb = 1; data_mem_we = 1;
                data_mem_sel = 8'hFF; data_mem_addr = 32'h3C;
                data_mem_data_out = 64'h5;
                if (core_ack && data_mem_ack) next_state = DONE;
            end
            DONE: begin end
            default: next_state = IDLE;
        endcase
    end
endmodule

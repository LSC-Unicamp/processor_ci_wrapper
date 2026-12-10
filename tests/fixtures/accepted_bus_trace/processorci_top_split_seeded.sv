// Synthetic classic bus master. Each port writes then reads its own word.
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
    typedef enum logic [1:0] {START, STORE, LOAD, DONE} stage_t;
    stage_t core_stage, data_stage;

    function automatic stage_t advance(stage_t stage, logic ack);
        case (stage)
            START:   return STORE;
            STORE:   return ack ? LOAD : STORE;
            LOAD:    return ack ? DONE : LOAD;
            default: return DONE;
        endcase
    endfunction

    always_ff @(posedge sys_clk or negedge rst_n) begin
        if (!rst_n) begin
            core_stage <= START;
            data_stage <= START;
        end else begin
            core_stage <= advance(core_stage, core_ack);
            data_stage <= advance(data_stage, data_mem_ack);
        end
    end

    assign core_cyc = core_stage == STORE || core_stage == LOAD;
    assign core_stb = core_cyc;
    assign core_we = core_stage == STORE;
    assign core_sel = 4'hF;
    assign core_addr = 32'h0000_003C;
    assign core_data_out = 32'h0000_0005;

    assign data_mem_cyc = data_stage == STORE || data_stage == LOAD;
    assign data_mem_stb = data_mem_cyc;
    assign data_mem_we = data_stage == STORE;
    assign data_mem_sel = 4'hF;
    assign data_mem_addr = 32'h0000_0044;
    assign data_mem_data_out = 32'h55AA_3322;
endmodule

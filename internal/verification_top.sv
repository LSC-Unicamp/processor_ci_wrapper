`timescale 1ns / 1ps

`undef TRACE_EXECUTION
`define SYNTHESIS 1

module verification_top (
    input logic clk,  // Clock de sistema
    input logic rst_n, // Reset do sistema

    output logic cyc,
    output logic stb,
    output logic we,
    output logic [3:0] sel,
    output logic ack,
    output logic [31:0] addr,
    output logic [31:0] data_out,
    output logic [31:0] data_in,

    // Explicit trace taps. The selected legacy outputs above may point to
    // data_mem, so expose the core bus separately for per-port edge evidence.
    output logic monitor_data_mem_present,
    output logic monitor_core_cyc,
    output logic monitor_core_stb,
    output logic monitor_core_we,
    output logic [3:0] monitor_core_sel,
    output logic monitor_core_ack,
    output logic [31:0] monitor_core_addr,
    output logic [31:0] monitor_core_data_out,
    output logic [31:0] monitor_core_data_in
);

`ifndef RVBENCH_DATA_MEM_WIDTH
`define RVBENCH_DATA_MEM_WIDTH 32
`endif

logic [31:0] core_data_in;  // Dados de saída (para leitura)
logic        core_ack;      // Confirmação da transação
logic        core_cyc;      // Indica uma transação ativa
logic        core_stb;      // Indica uma solicitação ativa
logic        core_we;       // 1 = Write, 0 = Read

logic [3:0]  core_sel;      // Seletores de byte
logic [31:0] core_addr;     // Endereço
logic [31:0] core_data_out; // Dados de entrada (para escrita)

assign monitor_core_cyc = core_cyc;
assign monitor_core_stb = core_stb;
assign monitor_core_we = core_we;
assign monitor_core_sel = core_sel;
assign monitor_core_ack = core_ack;
assign monitor_core_addr = core_addr;
assign monitor_core_data_out = core_data_out;
assign monitor_core_data_in = core_data_in;

`ifdef ENABLE_SECOND_MEMORY
assign monitor_data_mem_present = 1'b1;
logic        data_mem_cyc;
logic        data_mem_stb;
logic        data_mem_we;
logic [`RVBENCH_DATA_MEM_WIDTH/8-1:0] data_mem_sel;
logic [31:0] data_mem_addr;
logic [`RVBENCH_DATA_MEM_WIDTH-1:0] data_mem_data_out;

logic [`RVBENCH_DATA_MEM_WIDTH-1:0] data_mem_data_in;
logic        data_mem_ack;
`else
assign monitor_data_mem_present = 1'b0;
`endif

`ifdef ENABLE_SECOND_MEMORY
assign cyc      = data_mem_cyc;
assign stb      = data_mem_stb;
assign we       = data_mem_we;
assign sel      = data_mem_sel;
assign ack      = data_mem_ack;
assign addr     = data_mem_addr;
assign data_out = data_mem_data_out;
assign data_in  = data_mem_data_in;
`else
assign cyc      = core_cyc;
assign stb      = core_stb;
assign we       = core_we;
assign sel      = core_sel;
assign ack      = core_ack;
assign addr     = core_addr;
assign data_out = core_data_out;
assign data_in  = core_data_in;
`endif

processorci_top ptop (
    .sys_clk           (clk),     
    .rst_n             (rst_n),   

    .core_cyc          (core_cyc),
    .core_stb          (core_stb),
    .core_we           (core_we),
    .core_sel          (core_sel),
    .core_addr         (core_addr),
    .core_data_out     (core_data_out),
    .core_data_in      (core_data_in),
    .core_ack          (core_ack)

    `ifdef ENABLE_SECOND_MEMORY
    ,
    .data_mem_cyc      (data_mem_cyc),
    .data_mem_stb      (data_mem_stb),
    .data_mem_we       (data_mem_we),
    .data_mem_sel      (data_mem_sel),
    .data_mem_addr     (data_mem_addr),
    .data_mem_data_out (data_mem_data_out),
    .data_mem_data_in  (data_mem_data_in),
    .data_mem_ack      (data_mem_ack)
    `endif
);

// Define WRAPPER_MEMORY_ACK_DELAY_CYCLES to override the internal responder
// latency. With no define, Memory uses its own default parameters.
Memory #(
    .MEMORY_FILE ("processor_ci_connector/internal/memory.hex"), // Arquivo de memória inicial
    .MEMORY_SIZE (4096)
`ifdef WRAPPER_MEMORY_ACK_DELAY_CYCLES
    , .ACK_DELAY_CYCLES (`WRAPPER_MEMORY_ACK_DELAY_CYCLES)
`endif
`ifdef WRAPPER_CORE_MEMORY_ACK_DELAY_SEED
    , .ACK_DELAY_SEED (`WRAPPER_CORE_MEMORY_ACK_DELAY_SEED)
`endif
`ifdef WRAPPER_SV_DUAL_CANCEL_SINK
    , .CANCEL_ON_RESET (1'b1)
`endif
) Memory (
    .clk    (clk),
    
    .cyc_i  (core_cyc),
    .stb_i  (core_stb),
    .we_i   (core_we),
    .sel_i  (core_sel),
    
    .addr_i (core_addr),
    .data_i (core_data_out),
    .data_o (core_data_in),

    .ack_o  (core_ack)
`ifdef WRAPPER_SV_DUAL_CANCEL_SINK
    , .cancel_n (rst_n)
`endif
);

`ifdef ENABLE_SECOND_MEMORY
// Instância da segunda memória
Memory #(
    .MEMORY_FILE (""),
    .MEMORY_SIZE (4096),
    .DATA_WIDTH (`RVBENCH_DATA_MEM_WIDTH)
`ifdef WRAPPER_MEMORY_ACK_DELAY_CYCLES
    , .ACK_DELAY_CYCLES (`WRAPPER_MEMORY_ACK_DELAY_CYCLES)
`endif
`ifdef WRAPPER_DATA_MEMORY_ACK_DELAY_SEED
    , .ACK_DELAY_SEED (`WRAPPER_DATA_MEMORY_ACK_DELAY_SEED)
`endif
`ifdef WRAPPER_SV_DUAL_CANCEL_SINK
    , .CANCEL_ON_RESET (1'b1)
`endif
) SecondMemory (
    .clk    (clk),
    
    .cyc_i  (data_mem_cyc),
    .stb_i  (data_mem_stb),
    .we_i   (data_mem_we),
    .sel_i  (data_mem_sel),

    .addr_i (data_mem_addr),
    .data_i (data_mem_data_out),
    .data_o (data_mem_data_in),

    .ack_o  (data_mem_ack)
`ifdef WRAPPER_SV_DUAL_CANCEL_SINK
    , .cancel_n (rst_n)
`endif
);
`endif

endmodule

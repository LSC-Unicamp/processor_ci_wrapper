`timescale 1ns/1ps

module p2a_aquila_native_load_store_tb;
  localparam logic [31:0] NOP = 32'h00000013;
  localparam logic [31:0] LOAD = 32'h00002083; // lw x1, 0(x0)
  localparam logic [31:0] STORE = 32'h00102223; // sw x1, 4(x0)
  localparam logic [31:0] READ_WORD = 32'h11223344;
  localparam logic [255:0] PROGRAM_LINE = {{6{NOP}}, STORE, LOAD};
  logic clk_i = 1'b0;
  always #5 clk_i = ~clk_i;
  logic rst_i = 1'b1;
  logic M_IMEM_done_i = 1'b0;
  logic [255:0] M_IMEM_data_i = '0;
  logic M_DMEM_done_i = 1'b0;
  logic [255:0] M_DMEM_data_i = '0;
  wire M_IMEM_strobe_o;
  wire [31:0] M_IMEM_addr_o;
  wire M_DMEM_strobe_o;
  wire [31:0] M_DMEM_addr_o;
  wire M_DMEM_rw_o;
  wire [255:0] M_DMEM_data_o;
  wire [3:0] sim_data_sel_o;
  integer cycle = 0;
  integer imem_requests = 0;
  integer imem_responses = 0;
  integer dmem_requests = 0;
  integer dmem_responses = 0;
  logic [31:0] last_imem_addr = 32'hffffffff;
  logic [31:0] max_imem_addr = 0;
  logic [31:0] first_dmem_addr = 32'hffffffff;
  logic first_dmem_rw = 1'b1;
  logic [31:0] last_dmem_addr = 32'hffffffff;
  logic last_dmem_rw = 1'b1;
  logic [3:0] first_dmem_sel = 0;
  logic [31:0] second_dmem_addr = 32'hffffffff;
  logic second_dmem_rw = 1'b0;
  logic [3:0] second_dmem_sel = 0;
  logic [31:0] second_dmem_data = 0;

  aquila_top #(.HART_ID(0), .XLEN(32), .CLSIZE(256)) dut (
    .clk_i(clk_i), .rst_i(rst_i), .base_addr_i(32'h0),
    .M_IMEM_strobe_o(M_IMEM_strobe_o), .M_IMEM_addr_o(M_IMEM_addr_o),
    .M_IMEM_done_i(M_IMEM_done_i), .M_IMEM_data_i(M_IMEM_data_i),
    .M_DMEM_strobe_o(M_DMEM_strobe_o), .M_DMEM_addr_o(M_DMEM_addr_o),
    .M_DMEM_rw_o(M_DMEM_rw_o), .M_DMEM_data_o(M_DMEM_data_o),
    .M_DMEM_done_i(M_DMEM_done_i), .M_DMEM_data_i(M_DMEM_data_i),
    .M_DEVICE_strobe_o(), .M_DEVICE_addr_o(), .M_DEVICE_rw_o(),
    .M_DEVICE_byte_enable_o(), .M_DEVICE_data_o(),
    .M_DEVICE_data_ready_i(1'b0), .M_DEVICE_data_i('0),
    .sim_data_sel_o(sim_data_sel_o)
  );

  always @(posedge clk_i) begin
    cycle = cycle + 1;
    if (cycle == 5) rst_i <= 1'b0;
    if (!rst_i) begin
      if (cycle >= 9 && cycle <= 18)
        $display("AQUILA_STORE_TRACE cycle=%0d imem_strobe=%0d imem_addr=%08x imem_done=%0d pc=%08x iS=%0d dS=%0d stall_instr=%0d stall_data=%0d exe_re=%0d exe_we=%0d data_ready=%0d dmem_strobe=%0d dmem_addr=%08x dmem_rw=%0d dmem_sel=%x dmem_data=%08x dmem_done=%0d",
                 cycle, M_IMEM_strobe_o, M_IMEM_addr_o, M_IMEM_done_i,
                 dut.RISCV_CORE0.pcu_pc, dut.RISCV_CORE0.iS,
                 dut.RISCV_CORE0.dS, dut.RISCV_CORE0.stall_instr_fetch,
                 dut.RISCV_CORE0.stall_data_fetch,
                 dut.RISCV_CORE0.exe_re, dut.RISCV_CORE0.exe_we,
                 dut.RISCV_CORE0.data_ready_i, M_DMEM_strobe_o,
                 M_DMEM_addr_o, M_DMEM_rw_o, sim_data_sel_o,
                 M_DMEM_data_o[31:0], M_DMEM_done_i);
      if (M_IMEM_done_i) begin
        imem_responses = imem_responses + 1;
        M_IMEM_done_i <= 1'b0;
        if (imem_responses <= 3)
          $display("AQUILA_STORE_IMEM_RESPONSE cycle=%0d address=%08x", cycle, last_imem_addr);
      end else if (M_IMEM_strobe_o) begin
        last_imem_addr = M_IMEM_addr_o;
        if (M_IMEM_addr_o > max_imem_addr) max_imem_addr = M_IMEM_addr_o;
        imem_requests = imem_requests + 1;
        // The pinned SIMULATION top consumes only input bits [31:0].
        M_IMEM_data_i <= (M_IMEM_addr_o == 0) ? PROGRAM_LINE :
                         (M_IMEM_addr_o == 4) ? {{7{NOP}}, STORE} : {8{NOP}};
        M_IMEM_done_i <= 1'b1;
        if (imem_requests <= 3)
          $display("AQUILA_STORE_IMEM_REQUEST cycle=%0d address=%08x", cycle, M_IMEM_addr_o);
      end
      if (M_DMEM_done_i) begin
        dmem_responses = dmem_responses + 1;
        M_DMEM_done_i <= 1'b0;
        $display("AQUILA_STORE_DMEM_RESPONSE cycle=%0d index=%0d", cycle, dmem_responses);
      end else if (M_DMEM_strobe_o &&
                   (dmem_requests == 0 ||
                    M_DMEM_addr_o != last_dmem_addr ||
                    M_DMEM_rw_o != last_dmem_rw)) begin
        dmem_requests = dmem_requests + 1;
        last_dmem_addr = M_DMEM_addr_o;
        last_dmem_rw = M_DMEM_rw_o;
        M_DMEM_data_i <= {8{READ_WORD}};
        M_DMEM_done_i <= 1'b1;
        if (dmem_requests == 1) begin
          first_dmem_addr = M_DMEM_addr_o;
          first_dmem_rw = M_DMEM_rw_o;
          first_dmem_sel = sim_data_sel_o;
        end else if (dmem_requests == 2) begin
          second_dmem_addr = M_DMEM_addr_o;
          second_dmem_rw = M_DMEM_rw_o;
          second_dmem_sel = sim_data_sel_o;
          second_dmem_data = M_DMEM_data_o[31:0];
        end
        $display("AQUILA_STORE_DMEM_REQUEST cycle=%0d index=%0d address=%08x rw=%0d sel=%x data=%08x",
                 cycle, dmem_requests, M_DMEM_addr_o, M_DMEM_rw_o, sim_data_sel_o, M_DMEM_data_o[31:0]);
      end
    end
    if (cycle == 120) begin
      $display("AQUILA_STORE_RESULT imem_req=%0d imem_rsp=%0d dmem_req=%0d dmem_rsp=%0d first_addr=%08x first_rw=%0d first_sel=%x second_addr=%08x second_rw=%0d second_sel=%x second_data=%08x max_imem_addr=%08x",
               imem_requests, imem_responses, dmem_requests, dmem_responses,
               first_dmem_addr, first_dmem_rw, first_dmem_sel,
               second_dmem_addr, second_dmem_rw, second_dmem_sel,
               second_dmem_data, max_imem_addr);
      if (imem_requests < 2 || imem_responses < 2 || max_imem_addr < 8)
        $fatal(1, "instruction responder did not progress past load/store");
      if (dmem_requests != 2 || dmem_responses != 2)
        $fatal(1, "missing or extra native data request/response");
      if (first_dmem_addr != 0 || first_dmem_rw != 0 || first_dmem_sel != 4'hf)
        $fatal(1, "first data request is not the expected word load");
      if (second_dmem_addr != 4 || second_dmem_rw != 1 || second_dmem_sel != 4'hf)
        $fatal(1, "second data request is not the expected word store");
      if (second_dmem_data != READ_WORD)
        $fatal(1, "store did not carry the supplied load value");
      $finish;
    end
  end
endmodule

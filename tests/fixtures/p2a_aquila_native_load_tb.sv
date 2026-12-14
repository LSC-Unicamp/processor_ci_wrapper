`timescale 1ns/1ps

module p2a_aquila_native_load_tb;
  localparam logic [31:0] NOP = 32'h00000013;
  localparam logic [31:0] LOAD_X1_ZERO = 32'h00002083; // lw x1, 0(x0)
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
  logic [31:0] dmem_first_addr = 32'hffffffff;
  logic dmem_first_rw = 1'b1;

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
      if (M_IMEM_done_i) begin
        imem_responses = imem_responses + 1;
        M_IMEM_done_i <= 1'b0;
        if (imem_responses <= 3)
          $display("AQUILA_LOAD_IMEM_RESPONSE cycle=%0d address=%08x", cycle, last_imem_addr);
      end else if (M_IMEM_strobe_o && M_IMEM_addr_o != last_imem_addr) begin
        last_imem_addr = M_IMEM_addr_o;
        if (M_IMEM_addr_o > max_imem_addr) max_imem_addr = M_IMEM_addr_o;
        imem_requests = imem_requests + 1;
        M_IMEM_data_i <= (M_IMEM_addr_o == 0) ? {{7{NOP}}, LOAD_X1_ZERO} : {8{NOP}};
        M_IMEM_done_i <= 1'b1;
        if (imem_requests <= 3)
          $display("AQUILA_LOAD_IMEM_REQUEST cycle=%0d address=%08x", cycle, M_IMEM_addr_o);
      end
      if (M_DMEM_done_i) begin
        dmem_responses = dmem_responses + 1;
        M_DMEM_done_i <= 1'b0;
        $display("AQUILA_LOAD_DMEM_RESPONSE cycle=%0d address=%08x data=%08x",
                 cycle, dmem_first_addr, 32'h11223344);
      end else if (M_DMEM_strobe_o && dmem_requests == 0) begin
        dmem_requests = 1;
        dmem_first_addr = M_DMEM_addr_o;
        dmem_first_rw = M_DMEM_rw_o;
        M_DMEM_data_i <= {8{32'h11223344}};
        M_DMEM_done_i <= 1'b1;
        $display("AQUILA_LOAD_DMEM_REQUEST cycle=%0d address=%08x rw=%0d sel=%x",
                 cycle, dmem_first_addr, dmem_first_rw, sim_data_sel_o);
      end
    end
    if (cycle == 120) begin
      $display("AQUILA_LOAD_RESULT imem_req=%0d imem_rsp=%0d dmem_req=%0d dmem_rsp=%0d dmem_addr=%08x dmem_rw=%0d max_imem_addr=%08x",
               imem_requests, imem_responses, dmem_requests, dmem_responses,
               dmem_first_addr, dmem_first_rw, max_imem_addr);
      if (imem_requests < 1 || imem_responses < 1)
        $fatal(1, "missing first instruction request/response");
      if (dmem_requests != 1 || dmem_responses != 1)
        $fatal(1, "missing first data request/response");
      if (dmem_first_addr != 0 || dmem_first_rw != 0)
        $fatal(1, "first data request is not the expected load at address zero");
      $finish;
    end
  end
endmodule

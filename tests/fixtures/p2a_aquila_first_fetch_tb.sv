`timescale 1ns/1ps

module p2a_aquila_first_fetch_tb;
  logic clk_i = 1'b0;
  always #5 clk_i = ~clk_i;
  logic rst_i = 1'b1;
  logic M_IMEM_done_i = 1'b0;
  wire M_IMEM_strobe_o;
  wire [31:0] M_IMEM_addr_o;
  wire M_DMEM_strobe_o;
  wire [31:0] M_DMEM_addr_o;
  wire M_DMEM_rw_o;
  wire [255:0] M_DMEM_data_o;
  wire [3:0] sim_data_sel_o;
  integer cycle = 0;
  integer request_count = 0;
  integer response_count = 0;
  bit advanced = 1'b0;
  logic [31:0] first_addr = 32'h0;

  aquila_top #(.HART_ID(0), .XLEN(32), .CLSIZE(256)) dut (
    .clk_i(clk_i), .rst_i(rst_i), .base_addr_i(32'h0),
    .M_IMEM_strobe_o(M_IMEM_strobe_o), .M_IMEM_addr_o(M_IMEM_addr_o),
    .M_IMEM_done_i(M_IMEM_done_i),
    .M_IMEM_data_i({8{32'h00000013}}),
    .M_DMEM_strobe_o(M_DMEM_strobe_o), .M_DMEM_addr_o(M_DMEM_addr_o),
    .M_DMEM_rw_o(M_DMEM_rw_o), .M_DMEM_data_o(M_DMEM_data_o),
    .M_DMEM_done_i(1'b0), .M_DMEM_data_i('0),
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
        response_count = response_count + 1;
        $display("AQUILA_IMEM_RESPONSE cycle=%0d address=%08x data=%08x",
                 cycle, first_addr, 32'h00000013);
      end
      if (M_IMEM_strobe_o && request_count == 0) begin
        request_count = 1;
        first_addr = M_IMEM_addr_o;
        M_IMEM_done_i <= 1'b1;
        $display("AQUILA_IMEM_REQUEST cycle=%0d address=%08x", cycle, first_addr);
      end else begin
        M_IMEM_done_i <= 1'b0;
        if (response_count != 0 && M_IMEM_strobe_o && M_IMEM_addr_o != first_addr) begin
          advanced = 1'b1;
          $display("AQUILA_IMEM_ADVANCE cycle=%0d address=%08x", cycle, M_IMEM_addr_o);
        end
      end
    end
    if (cycle == 80) begin
      $display("AQUILA_FIRST_FETCH_RESULT requests=%0d responses=%0d advanced=%0d first=%08x",
               request_count, response_count, advanced, first_addr);
      if (request_count != 1 || response_count != 1)
        $fatal(1, "first fetch request/response did not complete");
      $finish;
    end
  end
endmodule

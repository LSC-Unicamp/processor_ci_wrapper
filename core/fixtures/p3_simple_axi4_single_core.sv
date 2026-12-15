
module fixture_core (
  input logic clk_i, input logic rst_ni,
  output logic [31:0] AXI_AWADDR, output logic [3:0] AXI_AWID,
  output logic AXI_AWVALID, input logic AXI_AWREADY,
  output logic [31:0] AXI_WDATA, output logic [3:0] AXI_WSTRB,
  output logic AXI_WVALID, input logic AXI_WREADY,
  input logic [3:0] AXI_BID, input logic [1:0] AXI_BRESP, input logic AXI_BVALID, output logic AXI_BREADY,
  output logic [31:0] AXI_ARADDR, output logic [3:0] AXI_ARID,
  output logic AXI_ARVALID, input logic AXI_ARREADY,
  input logic [3:0] AXI_RID, input logic [31:0] AXI_RDATA, input logic [1:0] AXI_RRESP,
  input logic AXI_RVALID, output logic AXI_RREADY
);
  int unsigned cycles;
  logic aw_done, w_done, ar_done;
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      cycles <= 0;
      aw_done <= 0;
      w_done <= 0;
      ar_done <= 0;
    end else begin
      cycles <= cycles + 1;
      if (AXI_AWVALID && AXI_AWREADY) aw_done <= 1;
      if (AXI_WVALID && AXI_WREADY) w_done <= 1;
      if (AXI_ARVALID && AXI_ARREADY) ar_done <= 1;
    end
  end
  assign AXI_AWADDR = 32'h00001040;
  assign AXI_AWID = 4'h5;
  assign AXI_AWVALID = (cycles >= 1) && !aw_done;
  assign AXI_WDATA = 32'hA1B2C3D4;
  assign AXI_WSTRB = 4'hD;
  assign AXI_WVALID = (cycles >= 7) && !w_done;
  assign AXI_BREADY = cycles >= 22;
  assign AXI_ARADDR = 32'h00001040;
  assign AXI_ARID = 4'h3;
  assign AXI_ARVALID = (cycles >= 17) && !ar_done;
  assign AXI_RREADY = cycles >= 37;
endmodule

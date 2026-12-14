
module fixture_core (
  input logic clk_i, input logic rst_ni,
  output logic [31:0] AWADDR, output logic [2:0] AWPROT,
  output logic AWVALID, input logic AWREADY,
  output logic [31:0] WDATA, output logic [3:0] WSTRB,
  output logic WVALID, input logic WREADY,
  input logic [1:0] BRESP, input logic BVALID, output logic BREADY,
  output logic [31:0] ARADDR, output logic [2:0] ARPROT,
  output logic ARVALID, input logic ARREADY,
  input logic [31:0] RDATA, input logic [1:0] RRESP,
  input logic RVALID, output logic RREADY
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
      if (AWVALID && AWREADY) aw_done <= 1;
      if (WVALID && WREADY) w_done <= 1;
      if (ARVALID && ARREADY) ar_done <= 1;
    end
  end
  assign AWADDR = 32'h00001040;
  assign AWPROT = 0;
  assign AWVALID = (cycles >= 1) && !aw_done;
  assign WDATA = 32'hA1B2C3D4;
  assign WSTRB = 4'hD;
  assign WVALID = (cycles >= 7) && !w_done;
  assign BREADY = cycles >= 22;
  assign ARADDR = 32'h00002084;
  assign ARPROT = 0;
  assign ARVALID = (cycles >= 17) && !ar_done;
  assign RREADY = cycles >= 37;
endmodule

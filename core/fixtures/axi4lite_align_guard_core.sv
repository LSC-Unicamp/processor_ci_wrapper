module fixture_core (
  input logic clk_i, rst_ni,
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
  typedef enum logic [3:0] {
    BAD_AW, BAD_W, BAD_B, BAD_B_TAKE, BAD_AR, BAD_R, BAD_R_TAKE,
    GOOD_AW, GOOD_W, GOOD_B, GOOD_B_TAKE, GOOD_AR, GOOD_R,
    GOOD_R_TAKE, DONE
  } phase_t;
  phase_t phase;
  integer held;
  logic done;
  assign AWADDR = phase == BAD_AW ? 32'h1041 : 32'h1040;
  assign AWPROT = 0;
  assign AWVALID = phase == BAD_AW || phase == GOOD_AW;
  assign WDATA = 32'hA1B2C3D4;
  assign WSTRB = 4'h1;
  assign WVALID = phase == BAD_W || phase == GOOD_W;
  assign BREADY = phase == BAD_B_TAKE || phase == GOOD_B_TAKE;
  assign ARADDR = phase == BAD_AR ? 32'h1042 : 32'h1040;
  assign ARPROT = 0;
  assign ARVALID = phase == BAD_AR || phase == GOOD_AR;
  assign RREADY = phase == BAD_R_TAKE || phase == GOOD_R_TAKE;
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin phase <= BAD_AW; held <= 0; done <= 0; end
    else case (phase)
      BAD_AW: if (AWVALID && AWREADY) phase <= BAD_W;
      BAD_W: if (WVALID && WREADY) phase <= BAD_B;
      BAD_B: begin
        if (held != 0 && !BVALID) $fatal(1,"invalid B vanished");
        if (BVALID) begin
          if (BRESP != 2'b10) $fatal(1,"invalid B not SLVERR");
          held <= held + 1;
          if (held == 2) begin held <= 0; phase <= BAD_B_TAKE; end
        end
      end
      BAD_B_TAKE: if (BVALID && BREADY) phase <= BAD_AR;
      BAD_AR: if (ARVALID && ARREADY) phase <= BAD_R;
      BAD_R: begin
        if (held != 0 && !RVALID) $fatal(1,"invalid R vanished");
        if (RVALID) begin
          if (RRESP != 2'b10 || RDATA != 0) $fatal(1,"invalid R mismatch");
          held <= held + 1;
          if (held == 2) begin held <= 0; phase <= BAD_R_TAKE; end
        end
      end
      BAD_R_TAKE: if (RVALID && RREADY) phase <= GOOD_AW;
      GOOD_AW: if (AWVALID && AWREADY) phase <= GOOD_W;
      GOOD_W: if (WVALID && WREADY) phase <= GOOD_B;
      GOOD_B: begin
        if (held != 0 && !BVALID) $fatal(1,"valid B vanished");
        if (BVALID) begin
          if (BRESP != 0) $fatal(1,"valid B not OKAY");
          held <= held + 1;
          if (held == 2) begin held <= 0; phase <= GOOD_B_TAKE; end
        end
      end
      GOOD_B_TAKE: if (BVALID && BREADY) phase <= GOOD_AR;
      GOOD_AR: if (ARVALID && ARREADY) phase <= GOOD_R;
      GOOD_R: begin
        if (held != 0 && !RVALID) $fatal(1,"valid R vanished");
        if (RVALID) begin
          if (RRESP != 0 || RDATA != 32'h112233D4)
            $fatal(1,"stored readback mismatch");
          held <= held + 1;
          if (held == 2) begin held <= 0; phase <= GOOD_R_TAKE; end
        end
      end
      GOOD_R_TAKE: if (RVALID && RREADY) begin phase <= DONE; done <= 1; end
      default: ;
    endcase
  end
endmodule

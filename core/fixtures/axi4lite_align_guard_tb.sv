module tb;
  logic clk=0, rst_n=0, core_cyc, core_stb, core_we, core_ack=0;
  logic [3:0] core_sel;
  logic [31:0] core_addr, core_data_out;
  logic [31:0] stored_word=32'h11223344;
  integer requests=0, acks=0, samples=0;
  logic [68:0] held;
  processorci_top dut(.sys_clk(clk),.rst_n(rst_n),.core_cyc(core_cyc),
    .core_stb(core_stb),.core_we(core_we),.core_sel(core_sel),
    .core_addr(core_addr),.core_data_out(core_data_out),
    .core_data_in(stored_word),.core_ack(core_ack));
  always @(negedge clk) begin
    core_ack=0;
    if (rst_n && core_cyc && core_stb) begin
      if (core_addr!=32'h1040 || (acks==0 && (!core_we || core_sel!=4'h1 ||
          core_data_out!=32'hA1B2C3D4)) ||
          (acks==1 && (core_we || core_sel!=4'hF)) || acks>1)
        $fatal(1,"invalid request reached WB or recovery fields mismatch");
      if (samples==0) begin
        requests++;
        held={core_addr,core_we,core_data_out,core_sel};
      end else if ({core_addr,core_we,core_data_out,core_sel}!==held)
        $fatal(1,"WB fields changed during delayed ACK");
      samples++;
      if (samples>2) $fatal(1,"duplicate WB request");
      if (samples==2) begin
        if (core_we) stored_word[7:0]=core_data_out[7:0];
        core_ack=1;
      end
    end else samples=0;
  end
  always @(posedge clk) if (rst_n && core_ack) begin
    if (!core_cyc || !core_stb) $fatal(1,"unqualified ACK");
    acks++;
  end
  task automatic tick; #5 clk=1; #1; #4 clk=0; #1; endtask
  initial begin
    tick();tick();rst_n=1;
    repeat (85) tick();
    if (!dut.Processor.done || requests!=2 || acks!=2 ||
        stored_word!=32'h112233D4 || core_cyc || core_stb)
      $fatal(1,"alignment rejection/recovery terminal mismatch");
    $display("AXI4LITE_SV_ALIGN_GUARD_PASS rejected=2 requests=2 acks=2 store=112233d4");
    $finish;
  end
  initial begin #1000 $fatal(1,"bounded watchdog"); end
endmodule

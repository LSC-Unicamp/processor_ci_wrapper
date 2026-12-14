
module tb;
  logic clk = 0, rst_n = 0;
  int reset_edges = 0;
  logic core_cyc, core_stb, core_we, core_ack = 0;
  logic [3:0] core_sel;
  logic [31:0] core_addr, core_data_out, core_data_in = 0;
  // Four byte-addressed locations starting at 0x1040; lane 1 must survive.
  logic [7:0] memory [0:3] = '{8'h44, 8'h33, 8'h22, 8'h11};
  logic [31:0] memory_word;
  assign memory_word = {memory[3], memory[2], memory[1], memory[0]};
  int cycle = 0, aw_count = 0, w_count = 0, ar_count = 0;
  int b_count = 0, r_count = 0, request_count = 0, ack_count = 0;
  int aw_cycle = -1, w_cycle = -1, ar_cycle = -1;
  int write_req_cycle = -1, write_ack_cycle = -1, b_cycle = -1;
  int read_req_cycle = -1, read_ack_cycle = -1, r_cycle = -1;
  int b_held = 0, r_held = 0, b_consumed = -1, r_consumed = -1;
  int sink_samples = 0;
  int unsigned byte_offset;
  logic wb_prev = 0, ack_issued = 0;
  logic [68:0] held_request;

  processorci_top dut (
    .sys_clk(clk), .rst_n(rst_n), .core_cyc(core_cyc),
    .core_stb(core_stb), .core_we(core_we), .core_sel(core_sel),
    .core_addr(core_addr), .core_data_out(core_data_out),
    .core_data_in(core_data_in), .core_ack(core_ack)
  );

  // Rising-edge samples are accepted channel transfers and WB ACKs.
  always @(posedge clk) if (rst_n) begin
    cycle++;
    if (dut.AXI_AWVALID && dut.AXI_AWREADY) begin
      aw_count++;
      if (aw_count != 1 || w_count != 0 || core_cyc || core_stb)
        $fatal(1, "AW mismatch cycle=%0d aw=%0d w=%0d wb=%0b/%0b", cycle, aw_count, w_count, core_cyc, core_stb);
      aw_cycle = cycle;
    end
    if (dut.AXI_WVALID && dut.AXI_WREADY) begin
      w_count++;
      if (w_count != 1 || aw_count != 1 || core_cyc || core_stb)
        $fatal(1, "W mismatch cycle=%0d aw=%0d w=%0d wb=%0b/%0b", cycle, aw_count, w_count, core_cyc, core_stb);
      w_cycle = cycle;
    end
    if (dut.AXI_ARVALID && dut.AXI_ARREADY) begin
      ar_count++;
      if (ar_count != 1 || b_consumed < 0 || core_cyc || core_stb || dut.AXI_BVALID)
        $fatal(1, "AR mismatch cycle=%0d ar=%0d b_consumed=%0d wb=%0b/%0b", cycle, ar_count, b_consumed, core_cyc, core_stb);
      ar_cycle = cycle;
    end
    if (core_cyc || core_stb) begin
      if (!(core_cyc && core_stb)) $fatal(1, "partial WB request cycle=%0d", cycle);
      if (!wb_prev) begin
        request_count++;
        held_request = {core_addr, core_we, core_data_out, core_sel};
        case (request_count)
          1: begin
            write_req_cycle = cycle;
            if (aw_count != 1 || w_count != 1 || ar_count != 0 || !core_we ||
                core_addr != 32'h00001040 || core_data_out != 32'hA1B2C3D4 || core_sel != 4'hD)
              $fatal(1, "write WB mismatch cycle=%0d addr=%h we=%b data=%h sel=%h counts=%0d/%0d/%0d", cycle, core_addr, core_we, core_data_out, core_sel, aw_count, w_count, ar_count);
          end
          2: begin
            read_req_cycle = cycle;
            if (ar_count != 1 || b_count != 1 || b_consumed < 0 || core_we || core_addr != 32'h00001040 || core_sel != 4'hF)
              $fatal(1, "read WB mismatch cycle=%0d addr=%h we=%b ar=%0d b=%0d", cycle, core_addr, core_we, ar_count, b_count);
          end
          default: $fatal(1, "duplicate WB request cycle=%0d count=%0d", cycle, request_count);
        endcase
      end
      if ({core_addr, core_we, core_data_out, core_sel} !== held_request)
        $fatal(1, "WB fields changed before ACK cycle=%0d request=%0d", cycle, request_count);
    end
    wb_prev = core_cyc && core_stb;
    if (core_ack) begin
      ack_count++;
      if (ack_count != request_count || ack_count > 2 || !core_cyc || !core_stb || sink_samples < 4)
        $fatal(1, "ACK mismatch cycle=%0d ack=%0d request=%0d samples=%0d", cycle, ack_count, request_count, sink_samples);
      if (ack_count == 1) write_ack_cycle = cycle;
      else read_ack_cycle = cycle;
    end
    if (dut.AXI_BVALID) begin
      if (ack_count != 1 || dut.AXI_BID !== 4'h5 || dut.AXI_BRESP !== 2'b00 || core_cyc || core_stb)
        $fatal(1, "B response mismatch cycle=%0d", cycle);
      if (b_cycle < 0) b_cycle = cycle;
      if (!dut.AXI_BREADY) b_held++;
      else begin
        b_count++;
        if (b_count != 1 || b_held < 3) $fatal(1, "B hold/consumption mismatch cycle=%0d", cycle);
        b_consumed = cycle;
      end
    end
    if (dut.AXI_RVALID) begin
      if (ack_count != 2 || dut.AXI_RID !== 4'h3 || dut.AXI_RRESP !== 2'b00 ||
          dut.AXI_RDATA !== 32'hA1B233D4 || core_cyc || core_stb)
        $fatal(1, "R response mismatch cycle=%0d data=%h resp=%b", cycle, dut.AXI_RDATA, dut.AXI_RRESP);
      if (r_cycle < 0) r_cycle = cycle;
      if (!dut.AXI_RREADY) r_held++;
      else begin
        r_count++;
        if (r_count != 1 || r_held < 3) $fatal(1, "R hold/consumption mismatch cycle=%0d", cycle);
        r_consumed = cycle;
      end
    end
    if (r_consumed >= 0 && cycle == r_consumed + 6) begin
      if (dut.AXI_BVALID || dut.AXI_RVALID || core_cyc || core_stb || core_ack ||
          memory_word !== 32'hA1B233D4 ||
          aw_count != 1 || w_count != 1 || ar_count != 1 || b_count != 1 || r_count != 1 ||
          request_count != 2 || ack_count != 2 ||
          !(aw_cycle < w_cycle && w_cycle < write_req_cycle && write_req_cycle < write_ack_cycle &&
            write_ack_cycle < b_cycle && b_cycle < b_consumed && b_consumed < ar_cycle &&
            ar_cycle < read_req_cycle && read_req_cycle < read_ack_cycle &&
            read_ack_cycle < r_cycle && r_cycle < r_consumed))
        $fatal(1, "final count/order or duplicate mismatch cycle=%0d aw/w/ar/b/r=%0d/%0d/%0d/%0d/%0d wb/ack=%0d/%0d", cycle, aw_count, w_count, ar_count, b_count, r_count, request_count, ack_count);
      $display("PUBLIC_SIMPLE_AXI_ACCEPTED_PASS memory=%h read=%h bid=5 rid=3 aw=%0d w=%0d write_wb=%0d write_ack=%0d b=%0d b_consume=%0d ar=%0d read_wb=%0d read_ack=%0d r=%0d r_consume=%0d held_b=%0d held_r=%0d", memory_word, dut.AXI_RDATA, aw_cycle, w_cycle, write_req_cycle, write_ack_cycle, b_cycle, b_consumed, ar_cycle, read_req_cycle, read_ack_cycle, r_cycle, r_consumed, b_held, r_held);
      $finish;
    end
  end

  // Independent falling-edge slave: four stable request samples per ACK.
  always @(negedge clk) if (!rst_n) begin
    core_ack = 0;
    sink_samples = 0;
    ack_issued = 0;
  end else if (core_cyc && core_stb) begin
    sink_samples++;
    core_ack = 0;
    if (sink_samples > 4) $fatal(1, "WB request persisted after ACK request=%0d", request_count);
    if (!ack_issued && sink_samples == 4) begin
      if (core_addr !== 32'h00001040) $fatal(1, "out-of-range byte address");
      byte_offset = core_addr - 32'h00001040;
      if (core_we) begin
        for (int lane = 0; lane < 4; lane++)
          if (core_sel[lane]) memory[byte_offset + lane] = core_data_out[8*lane +: 8];
      end else core_data_in = {memory[byte_offset + 3], memory[byte_offset + 2],
                               memory[byte_offset + 1], memory[byte_offset]};
      core_ack = 1;
      ack_issued = 1;
    end
  end else begin
    if (sink_samples > 0 && sink_samples != 4)
      $fatal(1, "WB request withdrawn before delayed ACK request=%0d samples=%0d", request_count, sink_samples);
    core_ack = 0;
    sink_samples = 0;
    ack_issued = 0;
  end

  always @(posedge clk) if (!rst_n) begin
    reset_edges++;
    if (reset_edges > 1 && (core_cyc || core_stb || core_ack))
      $fatal(1, "selected startup issued request or ACK during reset");
  end

  initial begin
    repeat (2) begin #5 clk = 1; #5 clk = 0; end
    if (reset_edges != 2) $fatal(1, "selected startup missed reset edges");
    rst_n = 1;
    repeat (55) begin
      #5 clk = 1;
      #5 clk = 0;
    end
    $fatal(1, "bounded sequence did not complete");
  end
  initial begin #600 $fatal(1, "bounded watchdog"); end
endmodule


module tb;
  logic clk = 0, reset = 1;
  logic iBusWishbone_CYC, iBusWishbone_STB, iBusWishbone_WE;
  logic [29:0] iBusWishbone_ADR;
  logic [31:0] iBusWishbone_DAT_MISO, iBusWishbone_DAT_MOSI;
  logic [3:0] iBusWishbone_SEL;
  logic iBusWishbone_ACK, iBusWishbone_ERR;
  logic [2:0] iBusWishbone_CTI;
  logic [1:0] iBusWishbone_BTE;
  logic dBusWishbone_CYC, dBusWishbone_STB, dBusWishbone_WE;
  logic [29:0] dBusWishbone_ADR;
  logic [31:0] dBusWishbone_DAT_MISO, dBusWishbone_DAT_MOSI;
  logic [3:0] dBusWishbone_SEL;
  logic dBusWishbone_ACK, dBusWishbone_ERR;
  logic [2:0] dBusWishbone_CTI;
  logic [1:0] dBusWishbone_BTE;

  logic core_cyc, core_stb, core_we;
  logic [3:0] core_sel;
  logic [31:0] core_addr, core_wdata;
  logic [31:0] core_rdata = 32'h0000_0013;
  logic core_ack = 0, core_err = 0;
  logic data_mem_cyc, data_mem_stb, data_mem_we;
  logic [3:0] data_mem_sel;
  logic [31:0] data_mem_addr, data_mem_wdata;
  logic [31:0] data_mem_rdata = 0;
  logic [31:0] stored_word = 0;
  logic data_mem_ack = 0, data_mem_err = 0;
  logic [31:0] split_data_image [0:7];
  int i_wait = 0, d_wait = 0;
  int i_sink_requests = 0, i_sink_responses = 0;
  int d_sink_requests = 0, d_sink_responses = 0;
  int cpu_i_responses = 0, cpu_d_responses = 0;
  int load_writebacks = 0, split_load_writebacks = 0, reset_edges = 0;
  int execution_markers = 0;
  initial begin
    split_data_image[0] = 32'h1234_5678;
    for (int word = 1; word < 8; word++)
      split_data_image[word] = 32'hdada_0001 + word;
  end
  logic [31:0] held_i_addr, held_i_wdata, held_d_addr, held_d_wdata;
  logic [29:0] held_i_word_addr;
  logic [2:0] held_i_cti;
  logic [1:0] held_i_bte;
  logic [3:0] held_i_sel, held_d_sel;
  logic held_i_we, held_d_we;

  logic i_sink_quiesced, d_sink_quiesced;
  assign i_sink_quiesced = !core_cyc && i_wait == 0 && !core_ack;
  assign d_sink_quiesced = !data_mem_cyc && d_wait == 0 && !data_mem_ack;

  processorci_top dut (
    .clk_core(clk), .rst_n(~reset),
    .core_sink_quiesced_i(i_sink_quiesced), .data_mem_sink_quiesced_i(d_sink_quiesced),
    .core_cyc(core_cyc), .core_stb(core_stb), .core_we(core_we),
    .core_sel(core_sel), .core_addr(core_addr),
    .core_data_out(core_wdata), .core_data_in(core_rdata), .core_ack(core_ack),
    .data_mem_cyc(data_mem_cyc), .data_mem_stb(data_mem_stb),
    .data_mem_we(data_mem_we), .data_mem_sel(data_mem_sel),
    .data_mem_addr(data_mem_addr), .data_mem_data_out(data_mem_wdata),
    .data_mem_data_in(data_mem_rdata), .data_mem_ack(data_mem_ack)
  );
  assign iBusWishbone_CYC = dut.i_cpu_cyc;
  assign iBusWishbone_STB = dut.i_cpu_stb;
  assign iBusWishbone_WE = dut.i_cpu_we;
  assign iBusWishbone_ADR = dut.i_cpu_adr;
  assign iBusWishbone_DAT_MISO = dut.i_cpu_rdata;
  assign iBusWishbone_DAT_MOSI = dut.i_cpu_wdata;
  assign iBusWishbone_SEL = dut.i_cpu_sel;
  assign iBusWishbone_ACK = dut.i_cpu_ack;
  assign iBusWishbone_ERR = dut.i_cpu_err;
  assign iBusWishbone_CTI = dut.i_cpu_cti;
  assign iBusWishbone_BTE = dut.i_cpu_bte;
  assign dBusWishbone_CYC = dut.d_cpu_cyc;
  assign dBusWishbone_STB = dut.d_cpu_stb;
  assign dBusWishbone_WE = dut.d_cpu_we;
  assign dBusWishbone_ADR = dut.d_cpu_adr;
  assign dBusWishbone_DAT_MISO = dut.d_cpu_rdata;
  assign dBusWishbone_DAT_MOSI = dut.d_cpu_wdata;
  assign dBusWishbone_SEL = dut.d_cpu_sel;
  assign dBusWishbone_ACK = dut.d_cpu_ack;
  assign dBusWishbone_ERR = dut.d_cpu_err;
  assign dBusWishbone_CTI = dut.d_cpu_cti;
  assign dBusWishbone_BTE = dut.d_cpu_bte;

  // Read a separate data image at the instruction address, then use the
  // uncached IO address for the original store/load result.
  function automatic logic [31:0] program_word(input logic [29:0] word_addr);
    case (word_addr)
      30'h2000_0000: program_word = 32'h8000_00b7;
      30'h2000_0001: program_word = 32'h0000_a203;
      30'h2000_0002: program_word = 32'hf000_10b7;
      30'h2000_0003: program_word = 32'h02a0_0113;
      30'h2000_0004: program_word = 32'h0020_a023;
      30'h2000_0005: program_word = 32'h0000_a183;
      default:       program_word = 32'h0000_0013;
    endcase
  endfunction

  always @(posedge clk) if (reset) begin
    reset_edges++;
    if (reset_edges > 2 &&
        (core_cyc || core_stb || data_mem_cyc || data_mem_stb ||
         core_ack || data_mem_ack || !i_sink_quiesced || !d_sink_quiesced))
      $fatal(1, "reset/quiescence sink attestation failed");
  end

  // Two independent sinks. ACK follows three checked stable falling-edge
  // samples. No response is derived combinationally from a CPU request.
  always @(negedge clk) begin
    if (reset) begin
      i_wait = 0; d_wait = 0; core_ack = 0; data_mem_ack = 0;
    end else begin
      if (core_cyc && core_stb) begin
        if (i_wait == 0) begin
          i_sink_requests++;
          held_i_addr = core_addr;
          held_i_word_addr = iBusWishbone_ADR;
          held_i_cti = iBusWishbone_CTI;
          held_i_bte = iBusWishbone_BTE;
          core_rdata = program_word(iBusWishbone_ADR);
          held_i_wdata = core_wdata;
          held_i_sel = core_sel;
          held_i_we = core_we;
          if (i_sink_requests <= 8 &&
              !(core_addr == (32'h8000_0000 + 4 * (i_sink_requests - 1)) &&
                iBusWishbone_ADR == (30'h2000_0000 + (i_sink_requests - 1)) &&
                !core_we && core_sel == 4'hf && core_wdata == 0 &&
                iBusWishbone_CTI == (i_sink_requests == 8 ? 3'b111 : 3'b010) &&
                iBusWishbone_BTE == 0))
            $fatal(1, "instruction beat %0d shape/word/byte/CTI mismatch: word=%h byte=%h cti=%b",
                   i_sink_requests, iBusWishbone_ADR, core_addr, iBusWishbone_CTI);
        end else if ({core_addr, core_wdata, core_sel, core_we,
                      iBusWishbone_ADR, iBusWishbone_CTI, iBusWishbone_BTE} !==
                     {held_i_addr, held_i_wdata, held_i_sel, held_i_we,
                      held_i_word_addr, held_i_cti, held_i_bte})
          $fatal(1, "instruction request or CTI/BTE changed before response");
        i_wait++;
        if (i_wait == 3) begin
          core_ack = 1;
          i_sink_responses++;
        end
        if (i_wait > 3) $fatal(1, "instruction request held past ACK");
      end else begin
        if (i_wait > 0 && i_wait != 3)
          $fatal(1, "instruction request withdrawn before delayed ACK");
        i_wait = 0;
        core_ack = 0;
      end
      if (data_mem_cyc && data_mem_stb) begin
        if (d_wait == 0) begin
          d_sink_requests++;
          held_d_addr = data_mem_addr;
          held_d_wdata = data_mem_wdata;
          held_d_sel = data_mem_sel;
          held_d_we = data_mem_we;
          if (d_sink_requests > 10 ||
              data_mem_addr != (d_sink_requests <= 8 ?
                  32'h8000_0000 + 4 * (d_sink_requests - 1) : 32'hf000_1000) ||
              dBusWishbone_ADR != (d_sink_requests <= 8 ?
                  30'h2000_0000 + (d_sink_requests - 1) : 30'h3c00_0400) ||
              data_mem_sel != 4'hf ||
              dBusWishbone_CTI != (d_sink_requests == 8 ? 3'b111 :
                                  d_sink_requests <= 7 ? 3'b010 : 3'b000) ||
              dBusWishbone_BTE != 2'b00 ||
              data_mem_we != (d_sink_requests == 9) ||
              (d_sink_requests == 9 && data_mem_wdata != 32'd42))
            $fatal(1, "data request %0d mismatch: addr=%h word=%h we=%b sel=%h cti=%b data=%h",
                   d_sink_requests, data_mem_addr, dBusWishbone_ADR,
                   data_mem_we, data_mem_sel, dBusWishbone_CTI, data_mem_wdata);
        end else if ({data_mem_addr, data_mem_wdata, data_mem_sel, data_mem_we} !==
                     {held_d_addr, held_d_wdata, held_d_sel, held_d_we})
          $fatal(1, "data request changed before response");
        d_wait++;
        if (d_wait == 3) begin
          if (data_mem_we) stored_word = data_mem_wdata;
          else if (d_sink_requests <= 8)
            data_mem_rdata = split_data_image[d_sink_requests - 1];
          else data_mem_rdata = stored_word;
          data_mem_ack = 1;
          d_sink_responses++;
        end
        if (d_wait > 3) $fatal(1, "data request held past ACK");
      end else begin
        if (d_wait > 0 && d_wait != 3)
          $fatal(1, "data request withdrawn before delayed ACK");
        d_wait = 0;
        data_mem_ack = 0;
      end
    end
  end

  always @(posedge clk) if (!reset) begin
    if (iBusWishbone_CYC && iBusWishbone_STB && iBusWishbone_ACK) begin
      if (iBusWishbone_ERR || iBusWishbone_DAT_MISO !== program_word(iBusWishbone_ADR) ||
          (cpu_i_responses < 8 &&
           (iBusWishbone_ADR != (30'h2000_0000 + cpu_i_responses) ||
            iBusWishbone_CTI != (cpu_i_responses == 7 ? 3'b111 : 3'b010))))
        $fatal(1, "CPU instruction response %0d mismatch: word=%h cti=%b err=%b",
               cpu_i_responses + 1, iBusWishbone_ADR, iBusWishbone_CTI,
               iBusWishbone_ERR);
      cpu_i_responses++;
      if (cpu_i_responses == 8)
        $display("VEX_PUBLIC_I_LINE_PHASE_PASS beats=8 last_word=%h last_byte=%h cti=%b bte=%b",
                 iBusWishbone_ADR, core_addr, iBusWishbone_CTI, iBusWishbone_BTE);
    end
    if (dut.Processor.lastStageIsFiring && dut.Processor.lastStagePc == 32'h8000_0018 &&
        dut.Processor.lastStageInstruction == 32'h0000_0013)
      execution_markers++;
    if (dBusWishbone_CYC && dBusWishbone_STB && dBusWishbone_ACK) begin
      if (dBusWishbone_ERR ||
          dBusWishbone_ADR != (cpu_d_responses <= 7 ?
              30'h2000_0000 + cpu_d_responses : 30'h3c00_0400) ||
          dBusWishbone_WE != (cpu_d_responses == 8) ||
          (cpu_d_responses == 0 && dBusWishbone_DAT_MISO != 32'h1234_5678) ||
          (cpu_d_responses == 9 && dBusWishbone_DAT_MISO != 32'd42))
        $fatal(1, "CPU data response %0d mismatch: adr=%h we=%b data=%h err=%b",
               cpu_d_responses + 1, dBusWishbone_ADR, dBusWishbone_WE,
               dBusWishbone_DAT_MISO, dBusWishbone_ERR);
      cpu_d_responses++;
    end
    if (dut.Processor.lastStageIsFiring &&
        dut.Processor.lastStagePc == 32'h8000_0004 &&
        dut.Processor.lastStageInstruction == 32'h0000_a203) begin
      if (!dut.Processor.lastStageRegFileWrite_valid ||
          dut.Processor.lastStageRegFileWrite_payload_address != 5'd4 ||
          dut.Processor.lastStageRegFileWrite_payload_data != 32'h1234_5678)
        $fatal(1, "split-image load writeback mismatch");
      split_load_writebacks++;
      $display("VEX_PUBLIC_SPLIT_IMAGE_PASS addr=80000000 instruction=800000b7 data=12345678");
    end
    if (dut.Processor.lastStageIsFiring &&
        dut.Processor.lastStagePc == 32'h8000_0014 &&
        dut.Processor.lastStageInstruction == 32'h0000_a183) begin
      if (!dut.Processor.lastStageRegFileWrite_valid ||
          dut.Processor.lastStageRegFileWrite_payload_address != 5'd3 ||
          dut.Processor.lastStageRegFileWrite_payload_data != 32'd42)
        $fatal(1, "load writeback mismatch: rd=%0d data=%h",
               dut.Processor.lastStageRegFileWrite_payload_address,
               dut.Processor.lastStageRegFileWrite_payload_data);
      load_writebacks++;
    end
  end

  task automatic tick;
    #5 clk = 1;
    #1;
    #4 clk = 0;
    #1;
  endtask
  // First sink ACK and twenty following pre-edge CPU/endpoint samples.
  int trace_cycle = 0;
  int first_data_ack_cycle = -1;
  always @(posedge clk) if (!reset) begin
    trace_cycle++;
    if (first_data_ack_cycle < 0 && data_mem_ack)
      first_data_ack_cycle = trace_cycle;
    if (first_data_ack_cycle >= 0 &&
        trace_cycle <= first_data_ack_cycle + 20)
      $display("DATA_TRACE cycle=%0d since_ack=%0d cpu_cyc=%b cpu_stb=%b cpu_we=%b cpu_adr=%h cpu_cti=%b io_rvalid=%b cache_valid=%b dbus_ready=%b ep_state=%0d sink_req=%0d sink_ack=%b sink_acks=%0d pc=%h retire=%b inst=%h",
               trace_cycle, trace_cycle - first_data_ack_cycle,
               dBusWishbone_CYC, dBusWishbone_STB, dBusWishbone_WE,
               dBusWishbone_ADR, dBusWishbone_CTI,
               dut.Processor.io_mem_cmd_rValid,
               dut.Processor.dataCache_1_io_mem_cmd_valid,
               dut.Processor.dBus_cmd_ready, dut.data_endpoint.state,
               d_sink_requests, data_mem_ack, d_sink_responses,
               dut.Processor.lastStagePc,
               dut.Processor.lastStageIsFiring,
               dut.Processor.lastStageInstruction);
  end

  initial begin
    bit completed = 0;
    repeat (8) tick();
    reset = 0;
    repeat (700) begin
      tick();
      if (execution_markers >= 1 && load_writebacks >= 1 &&
          split_load_writebacks >= 1 && d_sink_responses >= 10 &&
          cpu_d_responses >= 10) begin
        completed = 1;
        break;
      end
    end
    if (!completed || i_sink_requests < 8 || i_sink_responses < 8 ||
        cpu_i_responses < 8 || d_sink_requests != 10 || d_sink_responses != 10 ||
        cpu_d_responses != 10 || split_load_writebacks != 1 ||
        stored_word != 32'd42 || core_err || data_mem_err)
      $fatal(1, "store/load incomplete: i_req=%0d i_ack=%0d d_req=%0d d_ack=%0d cpu_d=%0d wb=%0d exec=%0d stored=%h",
             i_sink_requests, i_sink_responses, d_sink_requests,
             d_sink_responses, cpu_d_responses, load_writebacks,
             execution_markers, stored_word);
    $display("VEX_PUBLIC_DATA_PASS i_req=%0d i_ack=%0d d_req=%0d d_ack=%0d cpu_d=%0d wb=%0d exec=%0d stored=%h",
             i_sink_requests, i_sink_responses, d_sink_requests,
             d_sink_responses, cpu_d_responses, load_writebacks,
             execution_markers, stored_word);
    $finish;
  end
endmodule

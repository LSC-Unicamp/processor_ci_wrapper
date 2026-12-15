module tb;
 logic clk=0, rst_n=0, core_cyc, core_stb, core_we, core_ack=0;
 logic [3:0] core_sel;
 logic [31:0] core_addr, core_data_out;
 logic [31:0] stored_word=32'h11223344;
 integer write_samples=0, read_samples=0, acks=0;
 logic [68:0] held;
 processorci_top dut(.sys_clk(clk),.rst_n(rst_n),
   .core_cyc(core_cyc),.core_stb(core_stb),.core_we(core_we),
   .core_sel(core_sel),.core_addr(core_addr),.core_data_out(core_data_out),
   .core_data_in(stored_word),.core_ack(core_ack));
 always @(negedge clk) begin
   core_ack=0;
   if (rst_n && core_cyc && core_stb) begin
     if (core_addr!=32'h1040 || core_sel!=4'h2 || acks>1)
       $fatal(1,"WB address/mask or request count mismatch");
     if (acks==0) begin
       if (!core_we || core_data_out!=32'h0000AA00 ||
           stored_word!=32'h11223344)
         $fatal(1,"masked write or pre-store state mismatch");
       if (write_samples==0) held={core_addr,core_we,core_data_out,core_sel};
       else if ({core_addr,core_we,core_data_out,core_sel}!==held)
         $fatal(1,"held WB write fields changed");
       write_samples++;
       if (write_samples>3) $fatal(1,"duplicate WB write");
       if (write_samples==3) core_ack=1;
     end else begin
       if (core_we || stored_word!=32'h1122AA44)
         $fatal(1,"read before committed masked write");
       if (read_samples==0) held={core_addr,core_we,core_data_out,core_sel};
       else if ({core_addr,core_we,core_data_out,core_sel}!==held)
         $fatal(1,"held WB read fields changed");
       read_samples++;
       if (read_samples>2) $fatal(1,"duplicate WB read");
       if (read_samples==2) core_ack=1;
     end
   end
 end
 always @(posedge clk) if (rst_n && core_ack) begin
   if (!core_cyc || !core_stb) $fatal(1,"unqualified ACK");
   if (acks==0) begin
     if (!core_we || core_sel!=4'h2) $fatal(1,"write ACK fields changed");
     stored_word[15:8] <= core_data_out[15:8];
   end else if (acks==1) begin
     if (core_we || stored_word!=32'h1122AA44)
       $fatal(1,"read ACK lacks committed store");
   end else $fatal(1,"extra ACK");
   acks++;
 end
 task automatic tick; #5 clk=1; #1; #4 clk=0; #1; endtask
 initial begin
   tick(); tick(); rst_n=1;
   repeat (12) tick();
   if (write_samples!=3 || read_samples!=2 || acks!=2 ||
       stored_word!=32'h1122AA44 || core_cyc || core_stb ||
       !dut.Processor.completed)
     $fatal(1,"accepted/completed or terminal mismatch");
   $display("AHB_PUBLIC_SV_SINGLE_PASS write_samples=3 read_samples=2 ack=2 store=1122aa44 completed=1");
   $finish;
 end
 initial begin #220 $fatal(1,"bounded watchdog"); end
endmodule

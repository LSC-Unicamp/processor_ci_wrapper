module fixture_core (
 input logic clk_i, rst_ni,
 output logic [31:0] HADDR, output logic [1:0] HTRANS,
 output logic HWRITE, output logic [2:0] HSIZE, HBURST,
 output logic [3:0] HPROT, output logic HMASTLOCK,
 output logic [31:0] HWDATA, input logic [31:0] HRDATA,
 input logic HREADY, input logic [1:0] HRESP
);
 // The read returns to the same byte address after the write completes.
 logic [2:0] phase = 0;
 logic saw_write_wait = 0, saw_read_wait = 0, completed = 0;
 always @(posedge clk_i or negedge rst_ni) begin
   if (!rst_ni) begin
     phase <= 0; saw_write_wait <= 0; saw_read_wait <= 0; completed <= 0;
   end
   else begin
     case (phase)
       0: if (HREADY) phase <= 1;
       1: begin
         if (!HREADY) saw_write_wait <= 1;
         if (saw_write_wait && HREADY) begin
           if (HRESP != 0) $fatal(1, "AHB write response mismatch");
           phase <= 2;
         end
       end
       2: if (HREADY) phase <= 3;
       3: begin
         if (!HREADY) saw_read_wait <= 1;
         if (saw_read_wait && HREADY) begin
           if (HRDATA != 32'h1122AA44 || HRESP != 0)
             $fatal(1, "AHB stored readback mismatch");
           completed <= 1; phase <= 4;
         end
       end
       default: ;
     endcase
   end
 end
 assign HADDR = 32'h1041;
 assign HTRANS = rst_ni && (phase == 0 || phase == 2) ? 2'b10 : 2'b00;
 assign HWRITE = phase == 0 || phase == 1;
 assign HSIZE = 3'b000; assign HBURST = 0;
 assign HPROT = 0; assign HMASTLOCK = 0; assign HWDATA = 32'h0000AA00;
endmodule

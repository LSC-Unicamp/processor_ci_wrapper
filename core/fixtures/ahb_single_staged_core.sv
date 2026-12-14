module fixture_core (
 input logic clk_i, rst_ni,
 output logic [31:0] HADDR, output logic [1:0] HTRANS,
 output logic HWRITE, output logic [2:0] HSIZE, HBURST,
 output logic [3:0] HPROT, output logic HMASTLOCK,
 output logic [31:0] HWDATA, input logic [31:0] HRDATA,
 input logic HREADY, input logic [1:0] HRESP
);
 logic launched = 0, saw_wait = 0, completed = 0;
 always @(posedge clk_i or negedge rst_ni) begin
   if (!rst_ni) begin launched <= 0; saw_wait <= 0; completed <= 0; end
   else begin
     if (!launched && HTRANS == 2'b10 && HREADY) launched <= 1;
     if (launched && !HREADY) saw_wait <= 1;
     if (launched && saw_wait && HREADY && !completed) begin
       if (HRDATA != 32'hA5C31D72 || HRESP != 0)
         $fatal(1, "AHB read response mismatch");
       completed <= 1;
     end
   end
 end
 assign HADDR = 32'h1040; assign HTRANS = rst_ni && !launched ? 2'b10 : 2'b00;
 assign HWRITE = 0; assign HSIZE = 3'b010; assign HBURST = 0;
 assign HPROT = 0; assign HMASTLOCK = 0; assign HWDATA = 0;
endmodule

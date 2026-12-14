"""Selected generated SV AHB pending write reset and fresh byte write."""
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from test_p1a_ahb_public_profile import SV_CORE, render

ROOT=Path(__file__).resolve().parents[1]
PINS={
 'main.py':'07c94089fb7265aa1cb9e2ddd1ca383493887eff501fbcc252b9fa11c4404c0a',
 'core/make_wrapper.py':'d9d42fc964da7a97a8d2eb7dbd3288bb53e1f7716ca8b1acddd0c26201adcf7b',
 'core/bus_defines.py':'e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5',
 'internal/ahblite_to_wishbone.sv':'a4a642e3ab0aa94f13ebdd135855ffa0d98cd96ba46f2096e61f1144b02c2561',
 'templates/wrapper_sv.j2':'dcec084933aec5fc3702c62f8e3cc2d21930a48ba5c4404b00bbb1751762a64e',
 'tests/test_p1a_ahb_public_profile.py':'998a179f01925428d9181712d1c62d99652a62bc2cca888bf7d18a2eb7ceeb73',
}
CORE=SV_CORE.replace(
 " assign HADDR = 32'h1040; assign HTRANS = rst_ni ? 2'b10 : 2'b00;",
 """ logic armed=0, epoch=0, sent=0, saw_wait=0, completed=0;
 integer delay_count=0;
 always @(posedge clk_i or negedge rst_ni) begin
   if (!rst_ni) begin
     if (armed) epoch<=1;
     sent<=0; saw_wait<=0; completed<=0; delay_count<=0;
   end else begin
     armed<=1;
     if (epoch && delay_count<4) delay_count<=delay_count+1;
     if (!sent && HTRANS==2'b10 && HREADY) sent<=1;
     if (sent && !HREADY) saw_wait<=1;
     if (epoch && sent && saw_wait && HREADY) completed<=1;
   end
 end
 assign HADDR=epoch ? 32'h3001 : 32'h1000;
 assign HTRANS=rst_ni && !sent && (!epoch || delay_count>=4) ? 2'b10 : 2'b00;""",
).replace(' assign HWRITE = 0; assign HSIZE = 3\'b010; assign HBURST = 0;',
          " assign HWRITE = 1; assign HSIZE = epoch ? 3'b000 : 3'b010; assign HBURST = 0;")\
 .replace(' assign HPROT = 0; assign HMASTLOCK = 0; assign HWDATA = 0;',
          " assign HPROT = 0; assign HMASTLOCK = 0; assign HWDATA = epoch ? 32'hA1B2C3D4 : 32'h11223344;")
assert CORE!=SV_CORE
BENCH=r'''module tb;
 logic clk=0,rst_n=0,core_cyc,core_stb,core_we,core_ack=0;
 logic [3:0] core_sel;
 logic [31:0] core_addr,core_data_out;
 integer old_samples=0,fresh_samples=0,fresh_acks=0,old_timer=0;
 logic [68:0] old_fields,fresh_fields;
 processorci_top dut(.sys_clk(clk),.rst_n(rst_n),.core_cyc(core_cyc),
 .core_stb(core_stb),.core_we(core_we),.core_sel(core_sel),
 .core_addr(core_addr),.core_data_out(core_data_out),
 .core_data_in(32'h0),.core_ack(core_ack));
 always @(negedge clk) begin
   core_ack=0;
   if (!rst_n) old_timer=0;
   else begin
     if (core_cyc && core_stb) begin
       if (core_addr==32'h1000) begin
         if (!core_we || core_sel!=4'hF || core_data_out!=32'h11223344)
           $fatal(1,"old write fields");
         if (old_samples==0) begin
           old_fields={core_addr,core_we,core_data_out,core_sel};old_timer=9;
         end else if ({core_addr,core_we,core_data_out,core_sel}!==old_fields)
           $fatal(1,"old write not held");
         old_samples++;
       end else if (core_addr==32'h3000) begin
         if (!core_we || core_sel!=4'h2 || core_data_out!=32'hA1B2C3D4)
           $fatal(1,"fresh byte write fields");
         if (fresh_samples==0)
           fresh_fields={core_addr,core_we,core_data_out,core_sel};
         else if ({core_addr,core_we,core_data_out,core_sel}!==fresh_fields)
           $fatal(1,"fresh write not held");
         fresh_samples++;
         if (fresh_samples>3) $fatal(1,"duplicate fresh WB request");
         if (fresh_samples==3) core_ack=1;
       end else $fatal(1,"unsolicited request");
     end
     if (old_timer>0) begin
       old_timer--;
       if (old_timer==0) core_ack=1;
     end
   end
 end
 always @(posedge clk) if (rst_n && core_ack) begin
   if (!core_cyc || !core_stb || core_addr!=32'h3000 || !core_we)
     $fatal(1,"stale or unqualified ACK");
   fresh_acks++;
 end
 task automatic tick; #5 clk=1;#1;#4 clk=0;#1;endtask
 initial begin
   tick();tick();rst_n=1;
   while (old_samples<5) tick();
   if (old_samples!=5 || old_timer!=4 || core_ack || !core_cyc)
     $fatal(1,"old pending write mismatch");
   rst_n=0;#1;
   if (core_cyc || core_stb || core_ack) $fatal(1,"old WB survived reset");
   repeat(2) tick();rst_n=1;
   repeat(2) begin tick();if(core_cyc||core_stb||core_ack)
     $fatal(1,"stale request or ACK in gap");end
   repeat(12) tick();
   if (old_samples!=5 || fresh_samples!=3 || fresh_acks!=1 ||
       core_cyc || core_stb || !dut.Processor.completed)
     $fatal(1,"fresh completion count mismatch");
   $display("P1A_AHB_PUBLIC_SV_WRITE_RESET_PASS old_wb=5 old_ack=0 fresh_wb=3 fresh_ack=1 sel=2");
   $finish;
 end
 initial begin #320 $fatal(1,"bounded watchdog");end
endmodule
'''

def test_public_ahb_sv_write_reset(tmp_path:Path):
 for name,want in PINS.items():assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==want,name
 available=re.search(r'^MemAvailable:\s+(\d+)',Path('/proc/meminfo').read_text(),re.M)
 assert available and int(available.group(1))*1024>=12*1024**3
 assert shutil.disk_usage('/tmp').free>=4*1024**3
 core,cfg,wrapper=render(tmp_path/'selected',vhdl=False,core_text=CORE)
 assert hashlib.sha256(wrapper.read_bytes()).hexdigest()=='97659c1090ea307a65ad613055aaf573b1a7a409f2a49ed9e47902a955c4e1cb'
 assert wrapper.read_text().count("HOLD_SINGLE_REQUEST(1'b1)")==1
 bench=tmp_path/'tb.sv';bench.write_text(BENCH)
 obj=tmp_path/'obj';verilator=shutil.which('verilator');assert verilator
 calls=[[verilator,'--binary','--timing','--Wno-fatal','-j','1','-DSIMULATION',
         '--top-module','tb','--Mdir',str(obj),str(bench),str(wrapper),str(core),
         str(ROOT/'internal/ahblite_to_wishbone.sv')],[str(obj/'Vtb')]]
 receipt={'source_pins':PINS,'config_sha256':hashlib.sha256(cfg.read_bytes()).hexdigest(),
  'core_sha256':hashlib.sha256(core.read_bytes()).hexdigest(),
  'wrapper_sha256':hashlib.sha256(wrapper.read_bytes()).hexdigest(),
  'bench_sha256':hashlib.sha256(bench.read_bytes()).hexdigest(),'calls':[]}
 for index,argv in enumerate(calls):
  metric=tmp_path/f'time_{index}.txt'
  run=subprocess.run(['/usr/bin/time','-f','elapsed_s=%e peak_rss_kib=%M','-o',str(metric),*argv],
                     cwd=tmp_path,capture_output=True,text=True,timeout=120 if index==0 else 15)
  receipt['calls'].append({'argv':argv,'returncode':run.returncode,
   'time':metric.read_text().strip(),'stdout':run.stdout[-6000:],
   'stderr':run.stderr[-4000:],
   'scratch_bytes':sum(p.stat().st_size for p in tmp_path.rglob('*') if p.is_file())})
  (tmp_path/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
  assert run.returncode==0,receipt
 assert run.stdout.count('P1A_AHB_PUBLIC_SV_WRITE_RESET_PASS')==1
 if os.environ.get('P1A_AHB_PUBLIC_SV_WRITE_RESET_RECEIPT'):
  Path(os.environ['P1A_AHB_PUBLIC_SV_WRITE_RESET_RECEIPT']).write_text(json.dumps(receipt,indent=2)+'\n')

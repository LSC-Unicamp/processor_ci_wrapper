"""Selected public SV AHB NONSEQ SINGLE read-write-read sequence."""
import hashlib,json,os,re,shutil,subprocess
from pathlib import Path
from test_p1a_ahb_public_profile import SV_CORE,render
ROOT=Path(__file__).resolve().parents[1]
PINS={
 'main.py':'31693195c9c1c6b770027906db6bfe8935d16d17cf0700ce62dd008bdce3d10e',
 'core/make_wrapper.py':'67009a01af54ca8f6e7e22699e2bf37a18d2bc711dae1e51b6a3eec007a57f81',
 'core/bus_defines.py':'e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5',
 'internal/ahblite_to_wishbone.sv':'3b06301c777b5a22bb6664c5286995380807b584b5c475b6c0ea5a684560fe9d',
 'templates/wrapper_sv.j2':'dcec084933aec5fc3702c62f8e3cc2d21930a48ba5c4404b00bbb1751762a64e',
 'tests/test_p1a_ahb_public_profile.py':'83da73d635c927a8199420b0909bbf89f58d8e45eed808f067e35203bc11a983',
}
CORE=SV_CORE.replace(
 " assign HADDR = 32'h1040; assign HTRANS = rst_ni ? 2'b10 : 2'b00;",
 """ integer phase=0, accepted=0, completed=0;
 logic saw_wait=0;
 always @(posedge clk_i or negedge rst_ni) begin
   if (!rst_ni) begin phase<=0;accepted<=0;completed<=0;saw_wait<=0;end
   else if (phase==0 || phase==2 || phase==4) begin
     if (HREADY) begin accepted<=accepted+1;phase<=phase+1;end
   end else if (phase==1 || phase==3 || phase==5) begin
     if (!HREADY) saw_wait<=1;
     if (saw_wait && HREADY) begin
       if (phase==1 && (HRDATA!=32'h11111111 || HRESP!=0))
         $fatal(1,"first read response mismatch");
       if (phase==3 && HRESP!=0) $fatal(1,"write response mismatch");
       if (phase==5 && (HRDATA!=32'h22222222 || HRESP!=0))
         $fatal(1,"last read response mismatch");
       completed<=completed+1;phase<=phase+1;saw_wait<=0;
     end
   end
 end
 assign HADDR=phase<2 ? 32'h1000 : phase<4 ? 32'h1006 : 32'h1008;
 assign HTRANS=(phase==0 || phase==2 || phase==4) ? 2'b10 : 2'b00;""",
).replace(" assign HWRITE = 0; assign HSIZE = 3'b010; assign HBURST = 0;",
 " assign HWRITE = (phase==2 || phase==3); assign HSIZE = (phase==2 || phase==3) ? 3'b001 : 3'b010; assign HBURST = 0;")\
 .replace(' assign HPROT = 0; assign HMASTLOCK = 0; assign HWDATA = 0;',
          " assign HPROT = 0; assign HMASTLOCK = 0; assign HWDATA = 32'hA1B2C3D4;")
assert CORE!=SV_CORE
BENCH=r'''module tb;
 logic clk=0,rst_n=0,core_cyc,core_stb,core_we,core_ack=0;
 logic [3:0] core_sel;
 logic [31:0] core_addr,core_data_out;
 integer requests=0,acks=0,samples=0;
 logic [68:0] held;
 logic [31:0] last_addr=0;
 logic [31:0] read_data;
 assign read_data=core_addr==32'h1000 ? 32'h11111111 :
                  core_addr==32'h1008 ? 32'h22222222 : 32'h0;
 processorci_top dut(.sys_clk(clk),.rst_n(rst_n),.core_cyc(core_cyc),
 .core_stb(core_stb),.core_we(core_we),.core_sel(core_sel),
 .core_addr(core_addr),.core_data_out(core_data_out),
 .core_data_in(read_data),.core_ack(core_ack));
 always @(negedge clk) begin
  core_ack=0;
  if (rst_n && core_cyc && core_stb) begin
   if (core_addr!=last_addr) begin
    if (samples!=0 && samples!=3) $fatal(1,"prior request not completed");
    requests++;samples=0;last_addr=core_addr;
    if (requests>3) $fatal(1,"unsolicited request");
    held={core_addr,core_we,core_data_out,core_sel};
   end else if ({core_addr,core_we,core_data_out,core_sel}!==held)
     $fatal(1,"held WB fields changed");
   if (requests==1 && (core_addr!=32'h1000 || core_we || core_sel!=4'hF))
     $fatal(1,"first read fields");
   if (requests==2 && (core_addr!=32'h1004 || !core_we || core_sel!=4'hC ||
                       core_data_out!=32'hA1B2C3D4))
     $fatal(1,"halfword write fields");
   if (requests==3 && (core_addr!=32'h1008 || core_we || core_sel!=4'hF))
     $fatal(1,"last read fields");
   samples++;
   if (samples>3) $fatal(1,"duplicate WB sample");
   if (samples==3) core_ack=1;
  end
 end
 always @(posedge clk) if (rst_n && core_ack) begin
  if (!core_cyc || !core_stb || acks+1!=requests)
   $fatal(1,"unqualified or reordered ACK");
  acks++;
 end
 task automatic tick;#5 clk=1;#1;#4 clk=0;#1;endtask
 initial begin
  tick();tick();rst_n=1;
  repeat(35) tick();
  if (requests!=3 || acks!=3 || dut.Processor.accepted!=3 ||
      dut.Processor.completed!=3 || core_cyc || core_stb)
    $fatal(1,"accepted/completed or terminal counts");
  $display("P1A_AHB_PUBLIC_SV_ALTERNATING_PASS requests=3 acks=3 accepted=3 completed=3 reads=2 writes=1");
  $finish;
 end
 initial begin #500 $fatal(1,"bounded watchdog");end
endmodule
'''

def test_public_sv_ahb_alternating(tmp_path:Path):
 for name,want in PINS.items():assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==want,name
 available=re.search(r'^MemAvailable:\s+(\d+)',Path('/proc/meminfo').read_text(),re.M)
 assert available and int(available.group(1))*1024>=12*1024**3
 assert shutil.disk_usage('/tmp').free>=4*1024**3
 core,cfg,wrapper=render(tmp_path/'selected',vhdl=False,core_text=CORE)
 assert wrapper.read_text().count("HOLD_SINGLE_REQUEST(1'b1)")==1
 bench=tmp_path/'tb.sv';bench.write_text(BENCH)
 verilator=shutil.which('verilator');assert verilator
 obj=tmp_path/'obj'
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
  receipt['calls'].append({'argv':argv,'returncode':run.returncode,'time':metric.read_text().strip(),
   'stdout':run.stdout[-6000:],'stderr':run.stderr[-4000:],
   'scratch_bytes':sum(p.stat().st_size for p in tmp_path.rglob('*') if p.is_file())})
  (tmp_path/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
  assert run.returncode==0,receipt
 assert run.stdout.count('P1A_AHB_PUBLIC_SV_ALTERNATING_PASS')==1
 if os.environ.get('P1A_AHB_PUBLIC_SV_ALTERNATING_RECEIPT'):
  Path(os.environ['P1A_AHB_PUBLIC_SV_ALTERNATING_RECEIPT']).write_text(json.dumps(receipt,indent=2)+'\n')

"""One public selected AHB NONSEQ SINGLE read per HDL, independent WB sink."""
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
import pytest
from test_p1a_ahb_public_profile import SV_CORE, VHDL_CORE, render

ROOT = Path(__file__).resolve().parents[1]
PINS = {
    'main.py': 'dbe713b7d1ee424eeac1b39f4226bc89bb06ac040dbf6f587bc489a656c4ea3d',
    'core/make_wrapper.py': 'c6ad1370a7c6e1dee70b42555f42c010d1647158ed1a002d6b7760b79c8758dd',
    'core/bus_defines.py': 'e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5',
    'templates/wrapper_sv.j2': 'dcec084933aec5fc3702c62f8e3cc2d21930a48ba5c4404b00bbb1751762a64e',
    'templates/wrapper_vhdl.j2': '178b0f999f5a27f5cd9e368e87213c6046af262292f263057f92342f59a5fdf3',
    'internal/ahblite_to_wishbone.sv': '3b06301c777b5a22bb6664c5286995380807b584b5c475b6c0ea5a684560fe9d',
    'internal/ahblite_to_wishbone.vhd': '354213014882a0ccd4e062ef35e980a6db62b6e257eb10176914b2f04f90bebb',
    'tests/test_p1a_ahb_public_profile.py': '0fbdb821ceef23c57dd5207645eb79eb7441fa14abb6760bd2efaae092b56746',
}

SV_RUNTIME_CORE = SV_CORE.replace(
    " assign HADDR = 32'h1040; assign HTRANS = rst_ni ? 2'b10 : 2'b00;",
    """ logic launched = 0, saw_wait = 0, completed = 0;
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
 assign HADDR = 32'h1040; assign HTRANS = rst_ni && !launched ? 2'b10 : 2'b00;""",
)
VHDL_RUNTIME_CORE = VHDL_CORE.replace(
    'architecture rtl of fixture_core is begin',
    """architecture rtl of fixture_core is
 signal launched, saw_wait, completed : std_logic := '0';
begin
 process(clk_i, rst_ni) begin
   if rst_ni = '0' then
     launched <= '0'; saw_wait <= '0'; completed <= '0';
   elsif rising_edge(clk_i) then
     if launched = '0' and HTRANS = "10" and HREADY = '1' then launched <= '1'; end if;
     if launched = '1' and HREADY = '0' then saw_wait <= '1'; end if;
     if launched = '1' and saw_wait = '1' and HREADY = '1' and completed = '0' then
       assert HRDATA = x"A5C31D72" and HRESP = "00"
         report "AHB read response mismatch" severity failure;
       completed <= '1';
       report "AHB_PUBLIC_VHDL_CORE_COMPLETED" severity note;
     end if;
   end if;
 end process;""",
).replace('HTRANS <= "10" when rst_ni = \'1\' else "00";',
          'HTRANS <= "10" when rst_ni = \'1\' and launched = \'0\' else "00";')
assert SV_RUNTIME_CORE != SV_CORE and VHDL_RUNTIME_CORE != VHDL_CORE

SV_BENCH = r'''module tb;
 logic clk=0, rst_n=0, core_cyc, core_stb, core_we, core_ack=0;
 logic [3:0] core_sel;
 logic [31:0] core_addr, core_data_out;
 integer samples=0, acks=0;
 logic [68:0] held;
 processorci_top dut(.sys_clk(clk),.rst_n(rst_n),
   .core_cyc(core_cyc),.core_stb(core_stb),.core_we(core_we),
   .core_sel(core_sel),.core_addr(core_addr),.core_data_out(core_data_out),
   .core_data_in(32'hA5C31D72),.core_ack(core_ack));
 always @(negedge clk) begin
   core_ack=0;
   if (rst_n && core_cyc && core_stb) begin
     if (core_we || core_addr!=32'h1040 || core_sel!=4'hF)
       $fatal(1,"WB read fields mismatch or unsolicited write");
     if (samples==0) held={core_addr,core_we,core_data_out,core_sel};
     else if ({core_addr,core_we,core_data_out,core_sel}!==held)
       $fatal(1,"held WB fields changed");
     samples++;
     if (samples>3) $fatal(1,"duplicate WB request");
     if (samples==3) core_ack=1;
   end
 end
 always @(posedge clk) if (rst_n && core_ack) begin
   if (!core_cyc || !core_stb || core_we) $fatal(1,"unqualified ACK");
   acks++;
 end
 task automatic tick; #5 clk=1; #1; #4 clk=0; #1; endtask
 initial begin
   tick(); tick(); rst_n=1;
   repeat (12) tick();
   if (samples!=3 || acks!=1 || core_cyc || core_stb ||
       !dut.Processor.completed)
     $fatal(1,"accepted/completed or terminal mismatch");
   $display("AHB_PUBLIC_SV_SINGLE_PASS samples=3 ack=1 completed=1");
   $finish;
 end
 initial begin #220 $fatal(1,"bounded watchdog"); end
endmodule
'''
VHDL_BENCH = r'''library ieee;
use ieee.std_logic_1164.all;
use std.env.all;
entity tb is end entity;
architecture sim of tb is
 signal clk : std_logic := '0'; signal rst_n : std_logic := '0';
 signal core_cyc,core_stb,core_we : std_logic;
 signal core_sel : std_logic_vector(3 downto 0);
 signal core_addr,core_data_out : std_logic_vector(31 downto 0);
 signal core_ack : std_logic := '0';
 signal samples,acks : natural := 0;
begin
 clk <= not clk after 5 ns;
 dut : entity work.processorci_top port map (
   sys_clk=>clk,rst_n=>rst_n,core_cyc=>core_cyc,core_stb=>core_stb,
   core_we=>core_we,core_sel=>core_sel,core_addr=>core_addr,
   core_data_out=>core_data_out,core_data_in=>x"A5C31D72",core_ack=>core_ack);
 sink : process
   variable count : natural := 0;
   variable held : std_logic_vector(68 downto 0);
 begin
   wait until falling_edge(clk);
   core_ack <= '0';
   if rst_n='1' and core_cyc='1' and core_stb='1' then
     assert core_we='0' and core_addr=x"00001040" and core_sel=x"F"
       report "WB read fields mismatch or unsolicited write" severity failure;
     if count=0 then held:=core_addr & core_we & core_data_out & core_sel;
     else assert core_addr & core_we & core_data_out & core_sel=held
       report "held WB fields changed" severity failure; end if;
     count:=count+1; samples<=count;
     assert count<=3 report "duplicate WB request" severity failure;
     if count=3 then core_ack<='1'; end if;
   end if;
 end process;
 ack_guard : process(clk) begin
   if rising_edge(clk) and rst_n='1' and core_ack='1' then
     assert core_cyc='1' and core_stb='1' and core_we='0'
       report "unqualified ACK" severity failure;
     acks<=acks+1;
   end if;
 end process;
 stimulus : process begin
   wait for 12 ns; rst_n<='1';
   wait for 150 ns;
   assert samples=3 and acks=1 and core_cyc='0' and core_stb='0'
     report "accepted/completed or terminal mismatch" severity failure;
   report "AHB_PUBLIC_VHDL_SINGLE_PASS samples=3 ack=1" severity note;
   finish;
 end process;
 watchdog : process begin
   wait for 220 ns;
   assert false report "bounded watchdog" severity failure;
 end process;
end architecture;
'''

@pytest.mark.parametrize('vhdl', [False, True])
def test_public_ahb_single_read(vhdl: bool, tmp_path: Path):
    for name, expected in PINS.items():
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==expected, name
    available=re.search(r'^MemAvailable:\s+(\d+)',Path('/proc/meminfo').read_text(),re.M)
    assert available and int(available.group(1))*1024>=12*1024**3
    assert shutil.disk_usage('/tmp').free>=4*1024**3
    core,cfg,wrapper=render(tmp_path/'selected',vhdl=vhdl,
                            core_text=VHDL_RUNTIME_CORE if vhdl else SV_RUNTIME_CORE)
    bench=tmp_path/('tb.vhd' if vhdl else 'tb.sv')
    bench.write_text(VHDL_BENCH if vhdl else SV_BENCH)
    if vhdl:
        ghdl=shutil.which('ghdl'); assert ghdl
        calls=[[ghdl,'-a','--std=08',f'--workdir={tmp_path}',
                str(ROOT/'internal/ahblite_to_wishbone.vhd'),str(core),str(wrapper),str(bench)],
               [ghdl,'-e','--std=08',f'--workdir={tmp_path}','tb'],
               [ghdl,'-r','--std=08',f'--workdir={tmp_path}','tb','--assert-level=error','--stop-time=220ns']]
    else:
        verilator=shutil.which('verilator'); assert verilator
        obj=tmp_path/'obj'
        calls=[[verilator,'--binary','--timing','--Wno-fatal','-j','1','-DSIMULATION',
                '--top-module','tb','--Mdir',str(obj),str(bench),str(wrapper),str(core),
                str(ROOT/'internal/ahblite_to_wishbone.sv')],[str(obj/'Vtb')]]
    receipt={'source_pins':PINS,'core_sha256':hashlib.sha256(core.read_bytes()).hexdigest(),
             'wrapper_sha256':hashlib.sha256(wrapper.read_bytes()).hexdigest(),
             'bench_sha256':hashlib.sha256(bench.read_bytes()).hexdigest(),'calls':[]}
    for index,argv in enumerate(calls):
        metric=tmp_path/f'time_{index}.txt'
        run=subprocess.run(['/usr/bin/time','-f','elapsed_s=%e peak_rss_kib=%M','-o',str(metric),*argv],
                           cwd=tmp_path,capture_output=True,text=True,timeout=120 if not vhdl else 30)
        receipt['calls'].append({'argv':argv,'returncode':run.returncode,
           'time':metric.read_text().strip(),'stdout':run.stdout[-6000:],
           'stderr':run.stderr[-4000:],
           'scratch_bytes':sum(p.stat().st_size for p in tmp_path.rglob('*') if p.is_file())})
        (tmp_path/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
        assert run.returncode==0,receipt
    marker='AHB_PUBLIC_VHDL_SINGLE_PASS' if vhdl else 'AHB_PUBLIC_SV_SINGLE_PASS'
    assert run.stdout.count(marker)==1
    path=os.environ.get('P1A_AHB_PUBLIC_VHDL_RECEIPT' if vhdl else 'P1A_AHB_PUBLIC_SV_RECEIPT')
    if path: Path(path).write_text(json.dumps(receipt,indent=2)+'\n')

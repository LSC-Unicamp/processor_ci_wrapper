"""Selected generated VHDL AHB pending write reset and fresh byte write."""
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from test_p1a_ahb_public_profile import VHDL_CORE, render

ROOT=Path(__file__).resolve().parents[1]
PINS={
 'main.py':'07c94089fb7265aa1cb9e2ddd1ca383493887eff501fbcc252b9fa11c4404c0a',
 'core/make_wrapper.py':'d9d42fc964da7a97a8d2eb7dbd3288bb53e1f7716ca8b1acddd0c26201adcf7b',
 'core/bus_defines.py':'e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5',
 'internal/ahblite_to_wishbone.vhd':'7b29b14b49fea7906d8c9b6b1e367079c6f8462b17df480bd909931d215080ba',
 'templates/wrapper_vhdl.j2':'178b0f999f5a27f5cd9e368e87213c6046af262292f263057f92342f59a5fdf3',
 'tests/test_p1a_ahb_public_profile.py':'998a179f01925428d9181712d1c62d99652a62bc2cca888bf7d18a2eb7ceeb73',
}
CORE=VHDL_CORE.replace('architecture rtl of fixture_core is begin', '''architecture rtl of fixture_core is
 signal armed, epoch, sent, saw_wait, completed : std_logic := '0';
 signal delay_count : natural := 0;
begin
 process(clk_i) begin
   if rising_edge(clk_i) then
    if rst_ni='0' then
     if armed='1' then epoch<='1'; end if;
     sent<='0';saw_wait<='0';completed<='0';delay_count<=0;
    else
     armed<='1';
     if epoch='1' and delay_count<4 then delay_count<=delay_count+1; end if;
     if sent='0' and HTRANS="10" and HREADY='1' then sent<='1'; end if;
     if sent='1' and HREADY='0' then saw_wait<='1'; end if;
     if epoch='1' and sent='1' and saw_wait='1' and HREADY='1' and completed='0' then
       assert HRESP="00" report "fresh AHB response error" severity failure;
       completed<='1';
       report "AHB_PUBLIC_VHDL_FRESH_WRITE_COMPLETE" severity note;
     end if;
    end if;
   end if;
 end process;''').replace('HADDR <= x"00001040"; HTRANS <= "10" when rst_ni = \'1\' else "00";',
 '''HADDR <= x"00003001" when epoch='1' else x"00001000";
 HTRANS <= "10" when rst_ni='1' and sent='0' and
   (epoch='0' or delay_count>=4) else "00";''').replace(
 'HWRITE <= \'0\'; HSIZE <= "010"; HBURST <= "000";',
 'HWRITE <= \'1\'; HSIZE <= "000" when epoch=\'1\' else "010"; HBURST <= "000";').replace(
 "HPROT <= \"0000\"; HMASTLOCK <= '0'; HWDATA <= (others => '0');",
 "HPROT <= \"0000\"; HMASTLOCK <= '0'; HWDATA <= x\"A1B2C3D4\" when epoch='1' else x\"11223344\";")
assert CORE!=VHDL_CORE
BENCH=r'''library ieee;
use ieee.std_logic_1164.all;
use std.env.all;
entity tb is end entity;
architecture sim of tb is
 signal clk : std_logic := '0'; signal rst_n : std_logic := '0';
 signal core_cyc,core_stb,core_we : std_logic;
 signal core_sel : std_logic_vector(3 downto 0);
 signal core_addr,core_data_out : std_logic_vector(31 downto 0);
 signal core_ack : std_logic := '0';
 signal old_samples,fresh_samples,fresh_acks,pending_old_ack : natural := 0;
begin
 clk<=not clk after 5 ns;
 dut:entity work.processorci_top port map(
  sys_clk=>clk,rst_n=>rst_n,core_cyc=>core_cyc,core_stb=>core_stb,
  core_we=>core_we,core_sel=>core_sel,core_addr=>core_addr,
  core_data_out=>core_data_out,core_data_in=>x"00000000",core_ack=>core_ack);
 sink:process
  variable timer,old_count,new_count:natural:=0;
  variable old_fields,fresh_fields:std_logic_vector(68 downto 0);
 begin
  wait until falling_edge(clk); core_ack<='0';
  if rst_n='0' then timer:=0;pending_old_ack<=0;
  else
   if core_cyc='1' and core_stb='1' then
    if core_addr=x"00001000" then
     assert core_we='1' and core_sel=x"F" and core_data_out=x"11223344"
       report "old write fields" severity failure;
     if old_count=0 then old_fields:=core_addr & core_we & core_data_out & core_sel;timer:=9;
     else assert core_addr & core_we & core_data_out & core_sel=old_fields
       report "old write not held" severity failure;end if;
     old_count:=old_count+1;old_samples<=old_count;
    elsif core_addr=x"00003000" then
     assert core_we='1' and core_sel=x"2" and core_data_out=x"A1B2C3D4"
       report "fresh byte write fields" severity failure;
     if new_count=0 then fresh_fields:=core_addr & core_we & core_data_out & core_sel;
     else assert core_addr & core_we & core_data_out & core_sel=fresh_fields
       report "fresh write not held" severity failure;end if;
     new_count:=new_count+1;fresh_samples<=new_count;
     assert new_count<=3 report "duplicate fresh WB request" severity failure;
     if new_count=3 then core_ack<='1';end if;
    else assert false report "unsolicited request" severity failure;end if;
   end if;
   if timer>0 then timer:=timer-1;
     if timer=0 then core_ack<='1';end if;
   end if;
   pending_old_ack<=timer;
  end if;
 end process;
 ack_guard:process(clk) begin
  if rising_edge(clk) and rst_n='1' and core_ack='1' then
   assert core_cyc='1' and core_stb='1' and core_addr=x"00003000" and core_we='1'
     report "stale or unqualified ACK" severity failure;
   fresh_acks<=fresh_acks+1;
  end if;
 end process;
 stimulus:process begin
  wait for 12 ns;rst_n<='1';
  wait until old_samples=5;wait for 1 ns;
  assert pending_old_ack=4 and core_cyc='1' and core_stb='1' and core_ack='0'
    report "old pending write mismatch" severity failure;
  rst_n<='0';wait for 1 ns;
  assert core_cyc='0' and core_stb='0' and core_ack='0'
    report "old WB survived reset" severity failure;
  wait for 20 ns;rst_n<='1';
  for i in 1 to 2 loop
   wait until falling_edge(clk);wait for 1 ns;
   assert core_cyc='0' and core_stb='0' and core_ack='0'
     report "stale request or ACK in gap" severity failure;
  end loop;
  wait until fresh_acks=1 for 170 ns;
  assert fresh_acks=1 report "fresh ACK missing" severity failure;
  wait for 45 ns;
  assert old_samples=5 and fresh_samples=3 and fresh_acks=1 and
         core_cyc='0' and core_stb='0'
    report "fresh completion counts mismatch" severity failure;
  report "P1A_AHB_PUBLIC_VHDL_WRITE_RESET_PASS old_wb=5 old_ack=0 fresh_wb=3 fresh_ack=1 sel=2" severity note;
  finish;
 end process;
 watchdog:process begin
  wait for 350 ns;assert false report "bounded watchdog" severity failure;
 end process;
end architecture;
'''

def test_public_ahb_vhdl_write_reset(tmp_path:Path):
 for name,want in PINS.items():assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==want,name
 available=re.search(r'^MemAvailable:\s+(\d+)',Path('/proc/meminfo').read_text(),re.M)
 assert available and int(available.group(1))*1024>=12*1024**3
 assert shutil.disk_usage('/tmp').free>=4*1024**3
 core,cfg,wrapper=render(tmp_path/'selected',vhdl=True,core_text=CORE)
 assert hashlib.sha256(wrapper.read_bytes()).hexdigest()=='7463735b0d01269fe1ad9bc1a969002e94f902d2d70f87b31db50f882351f449'
 assert wrapper.read_text().count('HOLD_SINGLE_REQUEST => true')==1
 bench=tmp_path/'tb.vhd';bench.write_text(BENCH)
 ghdl=shutil.which('ghdl');assert ghdl
 calls=[[ghdl,'-a','--std=08',f'--workdir={tmp_path}',str(ROOT/'internal/ahblite_to_wishbone.vhd'),
         str(core),str(wrapper),str(bench)],
        [ghdl,'-e','--std=08',f'--workdir={tmp_path}','tb'],
        [ghdl,'-r','--std=08',f'--workdir={tmp_path}','tb','--assert-level=error','--stop-time=350ns']]
 receipt={'source_pins':PINS,'config_sha256':hashlib.sha256(cfg.read_bytes()).hexdigest(),
  'core_sha256':hashlib.sha256(core.read_bytes()).hexdigest(),
  'wrapper_sha256':hashlib.sha256(wrapper.read_bytes()).hexdigest(),
  'bench_sha256':hashlib.sha256(bench.read_bytes()).hexdigest(),'calls':[]}
 for index,argv in enumerate(calls):
  metric=tmp_path/f'time_{index}.txt'
  run=subprocess.run(['/usr/bin/time','-f','elapsed_s=%e peak_rss_kib=%M','-o',str(metric),*argv],
                     cwd=tmp_path,capture_output=True,text=True,timeout=30)
  receipt['calls'].append({'argv':argv,'returncode':run.returncode,
   'time':metric.read_text().strip(),'stdout':run.stdout[-6000:],
   'stderr':run.stderr[-4000:],
   'scratch_bytes':sum(p.stat().st_size for p in tmp_path.rglob('*') if p.is_file())})
  (tmp_path/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
  assert run.returncode==0,receipt
 assert run.stdout.count('P1A_AHB_PUBLIC_VHDL_WRITE_RESET_PASS')==1
 assert run.stdout.count('AHB_PUBLIC_VHDL_FRESH_WRITE_COMPLETE')==1
 if os.environ.get('P1A_AHB_PUBLIC_VHDL_WRITE_RESET_RECEIPT'):
  Path(os.environ['P1A_AHB_PUBLIC_VHDL_WRITE_RESET_RECEIPT']).write_text(json.dumps(receipt,indent=2)+'\n')

"""Selected public VHDL AHB NONSEQ SINGLE read-write-read sequence."""
import hashlib,json,os,re,shutil,subprocess
from pathlib import Path
from test_p1a_ahb_public_profile import VHDL_CORE,render
ROOT=Path(__file__).resolve().parents[1]
PINS={
 'main.py':'31693195c9c1c6b770027906db6bfe8935d16d17cf0700ce62dd008bdce3d10e',
 'core/make_wrapper.py':'67009a01af54ca8f6e7e22699e2bf37a18d2bc711dae1e51b6a3eec007a57f81',
 'core/bus_defines.py':'e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5',
 'internal/ahblite_to_wishbone.vhd':'354213014882a0ccd4e062ef35e980a6db62b6e257eb10176914b2f04f90bebb',
 'templates/wrapper_vhdl.j2':'178b0f999f5a27f5cd9e368e87213c6046af262292f263057f92342f59a5fdf3',
 'tests/test_p1a_ahb_public_profile.py':'83da73d635c927a8199420b0909bbf89f58d8e45eed808f067e35203bc11a983',
}
CORE=VHDL_CORE.replace('architecture rtl of fixture_core is begin','''architecture rtl of fixture_core is
 signal phase,accepted,completed : natural := 0;
 signal saw_wait : std_logic := '0';
begin
 process(clk_i,rst_ni) begin
  if rst_ni='0' then phase<=0;accepted<=0;completed<=0;saw_wait<='0';
  elsif rising_edge(clk_i) then
   if phase=0 or phase=2 or phase=4 then
    if HREADY='1' then accepted<=accepted+1;phase<=phase+1;end if;
   elsif phase=1 or phase=3 or phase=5 then
    if HREADY='0' then saw_wait<='1';end if;
    if saw_wait='1' and HREADY='1' then
     if phase=1 then
      assert HRDATA=x"11111111" and HRESP="00"
        report "first read response mismatch" severity failure;
     elsif phase=3 then
      assert HRESP="00" report "write response mismatch" severity failure;
     else
      assert HRDATA=x"22222222" and HRESP="00"
        report "last read response mismatch" severity failure;
     end if;
     completed<=completed+1;phase<=phase+1;saw_wait<='0';
    end if;
   elsif phase=6 then
    assert accepted=3 and completed=3
      report "AHB accepted/completed count mismatch" severity failure;
    report "AHB_PUBLIC_VHDL_ALTERNATING_CORE_DONE accepted=3 completed=3" severity note;
    phase<=7;
   end if;
  end if;
 end process;''').replace(
 'HADDR <= x"00001040"; HTRANS <= "10" when rst_ni = \'1\' else "00";',
 '''HADDR <= x"00001000" when phase<2 else x"00001006" when phase<4 else x"00001008";
 HTRANS <= "10" when phase=0 or phase=2 or phase=4 else "00";''').replace(
 'HWRITE <= \'0\'; HSIZE <= "010"; HBURST <= "000";',
 '''HWRITE <= '1' when phase=2 or phase=3 else '0';
 HSIZE <= "001" when phase=2 or phase=3 else "010";HBURST <= "000";''').replace(
 "HPROT <= \"0000\"; HMASTLOCK <= '0'; HWDATA <= (others => '0');",
 "HPROT <= \"0000\"; HMASTLOCK <= '0'; HWDATA <= x\"A1B2C3D4\";")
assert CORE!=VHDL_CORE
BENCH=r'''library ieee;
use ieee.std_logic_1164.all;
use std.env.all;
entity tb is end entity;
architecture sim of tb is
 signal clk:std_logic:='0';signal rst_n:std_logic:='0';
 signal core_cyc,core_stb,core_we:std_logic;
 signal core_sel:std_logic_vector(3 downto 0);
 signal core_addr,core_data_out:std_logic_vector(31 downto 0);
 signal core_data_in:std_logic_vector(31 downto 0);
 signal core_ack:std_logic:='0';
 signal requests,acks:natural:=0;
begin
 clk<=not clk after 5 ns;
 core_data_in<=x"11111111" when core_addr=x"00001000" else
               x"22222222" when core_addr=x"00001008" else x"00000000";
 dut:entity work.processorci_top port map(
  sys_clk=>clk,rst_n=>rst_n,core_cyc=>core_cyc,core_stb=>core_stb,
  core_we=>core_we,core_sel=>core_sel,core_addr=>core_addr,
  core_data_out=>core_data_out,core_data_in=>core_data_in,core_ack=>core_ack);
 sink:process
  variable count,samples:natural:=0;
  variable last_addr:std_logic_vector(31 downto 0):=(others=>'0');
  variable held:std_logic_vector(68 downto 0);
 begin
  wait until falling_edge(clk);core_ack<='0';
  if rst_n='1' and core_cyc='1' and core_stb='1' then
   if core_addr/=last_addr then
    assert samples=0 or samples=3 report "prior request incomplete" severity failure;
    count:=count+1;samples:=0;last_addr:=core_addr;
    assert count<=3 report "unsolicited request" severity failure;
    held:=core_addr & core_we & core_data_out & core_sel;
    requests<=count;
   else
    assert core_addr & core_we & core_data_out & core_sel=held
      report "held WB fields changed" severity failure;
   end if;
   if count=1 then
    assert core_addr=x"00001000" and core_we='0' and core_sel=x"F"
      report "first read fields" severity failure;
   elsif count=2 then
    assert core_addr=x"00001004" and core_we='1' and core_sel=x"C" and
           core_data_out=x"A1B2C3D4"
      report "halfword write fields" severity failure;
   else
    assert core_addr=x"00001008" and core_we='0' and core_sel=x"F"
      report "last read fields" severity failure;
   end if;
   samples:=samples+1;
   assert samples<=3 report "duplicate WB sample" severity failure;
   if samples=3 then core_ack<='1';end if;
  end if;
 end process;
 ack_guard:process(clk) begin
  if rising_edge(clk) and rst_n='1' and core_ack='1' then
   assert core_cyc='1' and core_stb='1' and acks+1=requests
     report "unqualified or reordered ACK" severity failure;
   acks<=acks+1;
  end if;
 end process;
 stimulus:process begin
  wait for 12 ns;rst_n<='1';wait for 360 ns;
  assert requests=3 and acks=3 and core_cyc='0' and core_stb='0'
    report "accepted/completed or terminal counts" severity failure;
  report "P1A_AHB_PUBLIC_VHDL_ALTERNATING_PASS requests=3 acks=3 reads=2 writes=1" severity note;
  finish;
 end process;
 watchdog:process begin
  wait for 420 ns;assert false report "bounded watchdog" severity failure;
 end process;
end architecture;
'''

def test_public_vhdl_ahb_alternating(tmp_path:Path):
 for name,want in PINS.items():assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==want,name
 available=re.search(r'^MemAvailable:\s+(\d+)',Path('/proc/meminfo').read_text(),re.M)
 assert available and int(available.group(1))*1024>=12*1024**3
 assert shutil.disk_usage('/tmp').free>=4*1024**3
 core,cfg,wrapper=render(tmp_path/'selected',vhdl=True,core_text=CORE)
 assert wrapper.read_text().count('HOLD_SINGLE_REQUEST => true')==1
 bench=tmp_path/'tb.vhd';bench.write_text(BENCH)
 ghdl=shutil.which('ghdl');assert ghdl
 calls=[[ghdl,'-a','--std=08',f'--workdir={tmp_path}',str(ROOT/'internal/ahblite_to_wishbone.vhd'),
  str(core),str(wrapper),str(bench)],[ghdl,'-e','--std=08',f'--workdir={tmp_path}','tb'],
  [ghdl,'-r','--std=08',f'--workdir={tmp_path}','tb','--assert-level=error','--stop-time=420ns']]
 receipt={'source_pins':PINS,'config_sha256':hashlib.sha256(cfg.read_bytes()).hexdigest(),
  'core_sha256':hashlib.sha256(core.read_bytes()).hexdigest(),
  'wrapper_sha256':hashlib.sha256(wrapper.read_bytes()).hexdigest(),
  'bench_sha256':hashlib.sha256(bench.read_bytes()).hexdigest(),'calls':[]}
 for index,argv in enumerate(calls):
  metric=tmp_path/f'time_{index}.txt'
  run=subprocess.run(['/usr/bin/time','-f','elapsed_s=%e peak_rss_kib=%M','-o',str(metric),*argv],
   cwd=tmp_path,capture_output=True,text=True,timeout=30)
  receipt['calls'].append({'argv':argv,'returncode':run.returncode,'time':metric.read_text().strip(),
   'stdout':run.stdout[-6000:],'stderr':run.stderr[-4000:],
   'scratch_bytes':sum(p.stat().st_size for p in tmp_path.rglob('*') if p.is_file())})
  (tmp_path/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
  assert run.returncode==0,receipt
 assert run.stdout.count('P1A_AHB_PUBLIC_VHDL_ALTERNATING_PASS')==1
 assert run.stdout.count('AHB_PUBLIC_VHDL_ALTERNATING_CORE_DONE')==1
 if os.environ.get('P1A_AHB_PUBLIC_VHDL_ALTERNATING_RECEIPT'):
  Path(os.environ['P1A_AHB_PUBLIC_VHDL_ALTERNATING_RECEIPT']).write_text(json.dumps(receipt,indent=2)+'\n')

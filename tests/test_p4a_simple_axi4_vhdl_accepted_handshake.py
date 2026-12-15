"""One bounded legacy/selected simple VHDL AXI4 handshake fixture."""

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / 'internal/axi4_to_wishbone.vhd'
PIN = '00cee624907a333161aa1b5709f35a0d1b72b32c966cdac654cfc8ee415ddf08'

BENCH = r'''
library ieee;
use ieee.std_logic_1164.all;
use std.env.all;

entity tb is
  generic (W_FIRST : boolean := false);
end entity;
architecture sim of tb is
  signal clk, rst_n : std_logic := '0';
  signal lawvalid, lwvalid, awvalid, wvalid, arvalid : std_logic := '0';
  signal bready, rready, ack : std_logic := '0';
  signal lawready, lwready, lcyc, lstb, lwe : std_logic;
  signal awready, wready, arready, bvalid, rvalid : std_logic;
  signal cyc, stb, we : std_logic;
  signal laddr, lwdata : std_logic_vector(31 downto 0);
  signal lsel : std_logic_vector(3 downto 0);
  signal addr, wdata, rdata, read_data : std_logic_vector(31 downto 0);
  signal sel, bid, rid : std_logic_vector(3 downto 0);
  signal bresp, rresp : std_logic_vector(1 downto 0);
  signal law_count, lw_count, lrequests : integer := 0;
  signal aw_count, w_count, ar_count, b_count, r_count : integer := 0;
  signal requests, acks : integer := 0;
begin
  legacy : entity work.axi4_to_wishbone_simple
    port map (
      clk=>clk, rst_n=>rst_n, AXI_AWID=>"0101", AXI_AWADDR=>x"00001000",
      AXI_AWVALID=>lawvalid, AXI_AWREADY=>lawready,
      AXI_WDATA=>x"A1B2C3D4", AXI_WSTRB=>"1101",
      AXI_WVALID=>lwvalid, AXI_WREADY=>lwready,
      AXI_BID=>open, AXI_BRESP=>open, AXI_BVALID=>open, AXI_BREADY=>'0',
      AXI_ARID=>"0000", AXI_ARADDR=>x"00000000",
      AXI_ARVALID=>'0', AXI_ARREADY=>open,
      AXI_RID=>open, AXI_RDATA=>open, AXI_RRESP=>open,
      AXI_RVALID=>open, AXI_RREADY=>'0',
      WB_CYC=>lcyc, WB_STB=>lstb, WB_WE=>lwe,
      WB_ADDR=>laddr, WB_WDATA=>lwdata, WB_SEL=>lsel,
      WB_RDATA=>(others=>'0'), WB_ACK=>'0');

  selected : entity work.axi4_to_wishbone_simple
    generic map (ACCEPTED_HANDSHAKE_OPT_IN=>true)
    port map (
      clk=>clk, rst_n=>rst_n, AXI_AWID=>"0101", AXI_AWADDR=>x"00001000",
      AXI_AWVALID=>awvalid, AXI_AWREADY=>awready,
      AXI_WDATA=>x"A1B2C3D4", AXI_WSTRB=>"1101",
      AXI_WVALID=>wvalid, AXI_WREADY=>wready,
      AXI_BID=>bid, AXI_BRESP=>bresp, AXI_BVALID=>bvalid, AXI_BREADY=>bready,
      AXI_ARID=>"0011", AXI_ARADDR=>x"00002000",
      AXI_ARVALID=>arvalid, AXI_ARREADY=>arready,
      AXI_RID=>rid, AXI_RDATA=>rdata, AXI_RRESP=>rresp,
      AXI_RVALID=>rvalid, AXI_RREADY=>rready,
      WB_CYC=>cyc, WB_STB=>stb, WB_WE=>we,
      WB_ADDR=>addr, WB_WDATA=>wdata, WB_SEL=>sel,
      WB_RDATA=>read_data, WB_ACK=>ack);

  monitor : process(clk)
  begin
    if rising_edge(clk) and rst_n='1' then
      if lawvalid='1' and lawready='1' then law_count<=law_count+1; end if;
      if lwvalid='1' and lwready='1' then lw_count<=lw_count+1; end if;
      if awvalid='1' and awready='1' then aw_count<=aw_count+1; end if;
      if wvalid='1' and wready='1' then w_count<=w_count+1; end if;
      if arvalid='1' and arready='1' then ar_count<=ar_count+1; end if;
      if bvalid='1' and bready='1' then b_count<=b_count+1; end if;
      if rvalid='1' and rready='1' then r_count<=r_count+1; end if;
      if ack='1' then
        assert cyc='1' and stb='1' report "ACK without request" severity failure;
        acks<=acks+1;
      end if;
    end if;
  end process;

  legacy_sink : process
  begin
    wait until falling_edge(clk);
    if rst_n='1' and lcyc='1' and lstb='1' and lrequests=0 then
      assert law_count=0 and lw_count=0 and lwe='1' and
             laddr=x"00001000" and lwdata=x"A1B2C3D4" and lsel="1101"
        report "legacy request did not precede sampled handshakes" severity failure;
      lrequests<=lrequests+1;
    end if;
  end process;

  sink : process
    variable samples : integer := 0;
    variable held : std_logic_vector(68 downto 0);
  begin
    wait until falling_edge(clk);
    if rst_n='0' then samples:=0; ack<='0'; read_data<=(others=>'0');
    elsif cyc='1' and stb='1' then
      if samples=0 then
        held:=addr & we & wdata & sel;
        if requests=0 then
          assert aw_count=1 and w_count=1 and ar_count=0 and we='1' and
                 addr=x"00001000" and wdata=x"A1B2C3D4" and sel="1101"
            report "write preceded AW/W handshake or fields changed" severity failure;
        elsif requests=1 then
          assert ar_count=1 and we='0' and addr=x"00002000"
            report "read preceded AR handshake or address changed" severity failure;
        else assert false report "duplicate WB request" severity failure;
        end if;
        requests<=requests+1;
      else
        assert (addr & we & wdata & sel)=held
          report "WB request changed before ACK" severity failure;
      end if;
      samples:=samples+1;
      assert samples<=2 report "request persisted after ACK" severity failure;
      if samples=2 then
        if we='0' then read_data<=x"C0FFEE12"; end if;
        ack<='1';
      end if;
    else
      if samples>0 then
        assert samples=2 report "WB request withdrawn before ACK" severity failure;
      end if;
      samples:=0; ack<='0';
    end if;
  end process;

  stimulus : process
    procedure tick is
    begin
      wait for 5 ns; clk<='1'; wait for 1 ns; clk<='0'; wait for 4 ns;
    end procedure;
  begin
    tick; rst_n<='1'; lawvalid<='1'; lwvalid<='1';
    if W_FIRST then wvalid<='1'; else awvalid<='1'; end if;
    tick;
    assert lrequests=1 and law_count=0 and lw_count=0
      report "legacy first-request phase mismatch" severity failure;
    if W_FIRST then
      assert aw_count=0 and w_count=1 and requests=0 and cyc='0'
        report "selected W-only request leak" severity failure;
      wvalid<='0'; awvalid<='1';
    else
      assert aw_count=1 and w_count=0 and requests=0 and cyc='0'
        report "selected AW-only request leak" severity failure;
      awvalid<='0'; wvalid<='1';
    end if;
    lawvalid<='0'; lwvalid<='0';
    tick;
    assert aw_count=1 and w_count=1 and requests=1 and cyc='1'
      report "separate AW/W acceptance mismatch" severity failure;
    awvalid<='0'; wvalid<='0';
    tick;
    assert acks=0 and bvalid='0' report "B before ACK" severity failure;
    tick;
    assert acks=1 and bvalid='1' and bid="0101" and bresp="00"
      report "write response mismatch" severity failure;
    tick;
    assert bvalid='1' and b_count=0 report "B not held" severity failure;
    bready<='1'; tick; bready<='0';
    assert b_count=1 and bvalid='0' report "B not consumed once" severity failure;
    arvalid<='1'; tick; arvalid<='0';
    assert ar_count=1 and requests=2 and cyc='1'
      report "read acceptance mismatch" severity failure;
    tick;
    assert acks=1 and rvalid='0' report "R before ACK" severity failure;
    tick;
    assert acks=2 and rvalid='1' and rid="0011" and rdata=x"C0FFEE12"
      report "read response mismatch" severity failure;
    tick;
    assert rvalid='1' and r_count=0 and rdata=x"C0FFEE12"
      report "R not held" severity failure;
    rready<='1'; tick;
    assert r_count=1 and rvalid='0' and requests=2 and acks=2 and
           aw_count=1 and w_count=1 and ar_count=1 and b_count=1
      report "selected final counts mismatch" severity failure;
    report "VHDL_SIMPLE_AXI_ACCEPTED legacy_early=1 aw=1 w=1 ar=1 wb=2 ack=2 b=1 r=1" severity note;
    finish;
  end process;
  watchdog : process
  begin
    wait for 200 ns;
    assert false report "bounded watchdog" severity failure;
  end process;
end architecture;
'''


def probe_simple_vhdl_axi4_accepted_handshake_once(tmp_path: Path):
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == PIN
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    ghdl = shutil.which('ghdl')
    assert ghdl
    bench = tmp_path / 'tb.vhd'
    bench.write_text(BENCH)
    commands = ([ghdl, '-a', '--std=08', str(ADAPTER), str(bench)],
                [ghdl, '-e', '--std=08', 'tb'],
                [ghdl, '-r', '--std=08', 'tb', '-gW_FIRST=false', '--assert-level=error', '--stop-time=200ns'],
                [ghdl, '-r', '--std=08', 'tb', '-gW_FIRST=true', '--assert-level=error', '--stop-time=200ns'])
    record = {'source_sha256': PIN, 'commands': [], 'results': []}
    for command in commands:
        metric = tmp_path / f'time_{len(record["results"])}.txt'
        result = subprocess.run(['/usr/bin/time', '-f', 'elapsed_s=%e peak_rss_kib=%M',
                                 '-o', str(metric), *command], cwd=tmp_path,
                                capture_output=True, text=True, timeout=30)
        record['commands'].append(command)
        record['results'].append({'returncode': result.returncode,
                                  'time': metric.read_text().strip() if metric.exists() else '',
                                  'stdout': result.stdout, 'stderr': result.stderr})
        (tmp_path / 'receipt.json').write_text(json.dumps(record, indent=2) + '\n')
        assert result.returncode == 0, record
    record['scratch_bytes'] = sum(p.stat().st_size for p in tmp_path.rglob('*') if p.is_file())
    (tmp_path / 'receipt.json').write_text(json.dumps(record, indent=2) + '\n')
    for result in record['results'][-2:]:
        assert 'VHDL_SIMPLE_AXI_ACCEPTED legacy_early=1 aw=1 w=1 ar=1 wb=2 ack=2 b=1 r=1' in result['stdout']
    assert hashlib.sha256(ADAPTER.read_bytes()).hexdigest() == PIN

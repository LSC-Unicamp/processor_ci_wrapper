"""Selected simple AXI4 Single rejects unaligned traffic and recovers."""

import hashlib
from pathlib import Path
import shutil
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    False: 'c882acb3ef8e5d0188de4fc14c2272b6c3b3d315f0447317f014988e0c5d1fdc',
    True: '138585911aab4a9e51264c3b1d563243e984f48ce4b87d37a0ff3e06a7e8c551',
}

SV = r"""
module tb;
  logic clk=0, rst_n=0, awvalid=0, wvalid=0, arvalid=0;
  logic bready=0, rready=0, ack=0;
  logic [31:0] awaddr=0, araddr=0, wb_rdata=32'h89abcdef;
  logic awready,wready,arready,bvalid,rvalid,cyc,stb,we;
  logic [3:0] bid,rid,sel;
  logic [1:0] bresp,rresp;
  logic [31:0] rdata,addr,wdata;
  int aw=0,w=0,ar=0,b=0,r=0,acks=0;
  axi4_to_wishbone_simple #(.ACCEPTED_HANDSHAKE_OPT_IN(1'b1),
      .SINGLE_ALIGNED_ADDR_GUARD(1'b1)) dut (
    .clk(clk),.rst_n(rst_n),
    .AXI_AWID(4'h5),.AXI_AWADDR(awaddr),.AXI_AWVALID(awvalid),.AXI_AWREADY(awready),
    .AXI_WDATA(32'h12345678),.AXI_WSTRB(4'hD),.AXI_WVALID(wvalid),.AXI_WREADY(wready),
    .AXI_BID(bid),.AXI_BRESP(bresp),.AXI_BVALID(bvalid),.AXI_BREADY(bready),
    .AXI_ARID(4'h3),.AXI_ARADDR(araddr),.AXI_ARVALID(arvalid),.AXI_ARREADY(arready),
    .AXI_RID(rid),.AXI_RDATA(rdata),.AXI_RRESP(rresp),.AXI_RVALID(rvalid),.AXI_RREADY(rready),
    .WB_CYC(cyc),.WB_STB(stb),.WB_WE(we),.WB_ADDR(addr),.WB_WDATA(wdata),.WB_SEL(sel),
    .WB_RDATA(wb_rdata),.WB_ACK(ack));
  always @(posedge clk) if (rst_n) begin
    if (awvalid&&awready) aw++;
    if (wvalid&&wready) w++;
    if (arvalid&&arready) ar++;
    if (bvalid&&bready) b++;
    if (rvalid&&rready) r++;
    if (ack) begin
      if (!(cyc&&stb)) $fatal(1,"ACK without WB request");
      acks++;
    end
  end
  task automatic tick;
    #5 clk=1; #1; #4 clk=0; #1;
  endtask
  task automatic chk(input bit ok,input string msg);
    if (!ok) $fatal(1,"%s",msg);
  endtask
  initial begin #300 $fatal(1,"guard watchdog"); end
  initial begin
    tick(); rst_n=1;
    awaddr=32'h1001; awvalid=1; wvalid=1; tick();
    chk(aw==1&&w==1&&bvalid&&bresp==2'b10&&bid==4'h5&&!cyc&&!stb&&acks==0,
        "invalid write not rejected after both handshakes");
    awvalid=0; wvalid=0; repeat(2) begin tick();
      chk(bvalid&&bresp==2'b10&&bid==4'h5&&!cyc&&!stb&&acks==0,
          "invalid B response not held without WB"); end
    bready=1; tick(); bready=0;
    chk(b==1&&!bvalid&&!cyc,"invalid B not retired once");
    araddr=32'h1002; arvalid=1; tick(); arvalid=0;
    chk(ar==1&&rvalid&&rresp==2'b10&&rid==4'h3&&rdata==0&&
        !cyc&&!stb&&acks==0,"invalid read not rejected without WB");
    repeat(2) begin tick();
      chk(rvalid&&rresp==2'b10&&rid==4'h3&&rdata==0&&
          !cyc&&!stb&&acks==0,"invalid R response not held"); end
    rst_n=0; tick();
    chk(!bvalid&&!rvalid&&!cyc&&!stb,"reset did not clear error response");
    rst_n=1; awaddr=32'h1000; awvalid=1; wvalid=1; tick();
    chk(cyc&&stb&&we&&addr==32'h1000&&wdata==32'h12345678&&sel==4'hD,
        "fresh aligned write not launched");
    awvalid=0; wvalid=0; tick();
    chk(cyc&&stb&&we&&!bvalid,"aligned request not held before ACK");
    ack=1; tick(); ack=0;
    chk(!cyc&&!stb&&bvalid&&bresp==0&&bid==4'h5&&acks==1,
        "aligned write response mismatch");
    bready=1; tick(); bready=0;
    chk(!bvalid,"aligned B did not retire");
    araddr=32'h1000; arvalid=1; tick(); arvalid=0;
    chk(cyc&&stb&&!we&&addr==32'h1000&&sel==4'hF,
        "fresh aligned read not launched");
    ack=1; tick(); ack=0;
    chk(!cyc&&!stb&&rvalid&&rresp==0&&rid==4'h3&&
        rdata==32'h89abcdef&&acks==2,"aligned read response mismatch");
    rready=1; tick();
    chk(!rvalid&&aw==2&&w==2&&ar==2&&b==2&&r==1&&acks==2,
        "final handshake counts mismatch");
    $display("SIMPLE_AXI_SV_ALIGN_GUARD_PASS rejected=2 acks=2");
    $finish;
  end
endmodule
"""

VHDL = r"""
library ieee;
use ieee.std_logic_1164.all;
use std.env.all;
entity tb is end entity;
architecture sim of tb is
  signal clk,rst_n,awvalid,wvalid,arvalid,bready,rready,ack : std_logic := '0';
  signal awaddr,araddr : std_logic_vector(31 downto 0) := (others=>'0');
  signal awready,wready,arready,bvalid,rvalid,cyc,stb,we : std_logic;
  signal bid,rid,sel : std_logic_vector(3 downto 0);
  signal bresp,rresp : std_logic_vector(1 downto 0);
  signal rdata,addr,wdata : std_logic_vector(31 downto 0);
  signal aw,w,ar,b,r,acks : integer := 0;
begin
  dut : entity work.axi4_to_wishbone_simple
    generic map (ACCEPTED_HANDSHAKE_OPT_IN=>true,SINGLE_ALIGNED_ADDR_GUARD=>true)
    port map (
      clk=>clk,rst_n=>rst_n,
      AXI_AWID=>"0101",AXI_AWADDR=>awaddr,AXI_AWVALID=>awvalid,AXI_AWREADY=>awready,
      AXI_WDATA=>x"12345678",AXI_WSTRB=>"1101",AXI_WVALID=>wvalid,AXI_WREADY=>wready,
      AXI_BID=>bid,AXI_BRESP=>bresp,AXI_BVALID=>bvalid,AXI_BREADY=>bready,
      AXI_ARID=>"0011",AXI_ARADDR=>araddr,AXI_ARVALID=>arvalid,AXI_ARREADY=>arready,
      AXI_RID=>rid,AXI_RDATA=>rdata,AXI_RRESP=>rresp,AXI_RVALID=>rvalid,AXI_RREADY=>rready,
      WB_CYC=>cyc,WB_STB=>stb,WB_WE=>we,WB_ADDR=>addr,WB_WDATA=>wdata,WB_SEL=>sel,
      WB_RDATA=>x"89ABCDEF",WB_ACK=>ack);
  monitor : process(clk)
  begin
    if rising_edge(clk) and rst_n='1' then
      if awvalid='1' and awready='1' then aw<=aw+1; end if;
      if wvalid='1' and wready='1' then w<=w+1; end if;
      if arvalid='1' and arready='1' then ar<=ar+1; end if;
      if bvalid='1' and bready='1' then b<=b+1; end if;
      if rvalid='1' and rready='1' then r<=r+1; end if;
      if ack='1' then
        assert cyc='1' and stb='1' report "ACK without WB" severity failure;
        acks<=acks+1;
      end if;
    end if;
  end process;
  stimulus : process
    procedure tick is
    begin
      wait for 5 ns; clk<='1'; wait for 1 ns; clk<='0'; wait for 4 ns;
    end procedure;
  begin
    tick; rst_n<='1';
    awaddr<=x"00001001"; awvalid<='1'; wvalid<='1'; tick;
    assert aw=1 and w=1 and bvalid='1' and bresp="10" and bid="0101" and
      cyc='0' and stb='0' and acks=0
      report "invalid write not rejected after both handshakes" severity failure;
    awvalid<='0'; wvalid<='0';
    for i in 1 to 2 loop tick;
      assert bvalid='1' and bresp="10" and bid="0101" and cyc='0' and stb='0' and acks=0
        report "invalid B not held without WB" severity failure;
    end loop;
    bready<='1'; tick; bready<='0';
    assert b=1 and bvalid='0' report "invalid B not retired" severity failure;
    araddr<=x"00001002"; arvalid<='1'; tick; arvalid<='0';
    assert ar=1 and rvalid='1' and rresp="10" and rid="0011" and rdata=x"00000000" and
      cyc='0' and stb='0' and acks=0
      report "invalid read not rejected" severity failure;
    for i in 1 to 2 loop tick;
      assert rvalid='1' and rresp="10" and rid="0011" and rdata=x"00000000" and
        cyc='0' and stb='0' and acks=0
        report "invalid R not held" severity failure;
    end loop;
    rst_n<='0'; tick;
    assert bvalid='0' and rvalid='0' and cyc='0' and stb='0'
      report "reset did not clear error" severity failure;
    rst_n<='1'; awaddr<=x"00001000"; awvalid<='1'; wvalid<='1'; tick;
    assert cyc='1' and stb='1' and we='1' and addr=x"00001000" and
      wdata=x"12345678" and sel="1101"
      report "fresh aligned write not launched" severity failure;
    awvalid<='0'; wvalid<='0'; tick;
    assert cyc='1' and stb='1' and we='1' and bvalid='0'
      report "aligned request not held" severity failure;
    ack<='1'; tick; ack<='0';
    assert cyc='0' and stb='0' and bvalid='1' and bresp="00" and bid="0101" and acks=1
      report "aligned write response mismatch" severity failure;
    bready<='1'; tick; bready<='0';
    assert bvalid='0' report "aligned B not retired" severity failure;
    araddr<=x"00001000"; arvalid<='1'; tick; arvalid<='0';
    assert cyc='1' and stb='1' and we='0' and addr=x"00001000" and sel="1111"
      report "fresh aligned read not launched" severity failure;
    ack<='1'; tick; ack<='0';
    assert cyc='0' and stb='0' and rvalid='1' and rresp="00" and rid="0011" and
      rdata=x"89ABCDEF" and acks=2 report "aligned read mismatch" severity failure;
    rready<='1'; tick;
    assert rvalid='0' and aw=2 and w=2 and ar=2 and b=2 and r=1 and acks=2
      report "final counts mismatch" severity failure;
    report "SIMPLE_AXI_VHDL_ALIGN_GUARD_PASS rejected=2 acks=2" severity note;
    finish;
  end process;
  watchdog : process
  begin
    wait for 300 ns; assert false report "guard watchdog" severity failure;
  end process;
end architecture;
"""


@pytest.mark.parametrize('is_vhdl', [False, True])
def test_selected_simple_axi4_alignment_guard(tmp_path: Path, is_vhdl: bool):
    adapter = ROOT / f"internal/axi4_to_wishbone.{'vhd' if is_vhdl else 'sv'}"
    assert hashlib.sha256(adapter.read_bytes()).hexdigest() == PINS[is_vhdl]
    mem = next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()
               if line.startswith('MemAvailable:'))
    assert mem >= 12 * 1024 * 1024
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    bench = tmp_path / ('tb.vhd' if is_vhdl else 'tb.sv')
    bench.write_text(VHDL if is_vhdl else SV)
    if is_vhdl:
        commands = (["ghdl", "-a", "--std=08", str(adapter), str(bench)],
                    ["ghdl", "-e", "--std=08", "tb"],
                    ["ghdl", "-r", "--std=08", "tb", "--assert-level=error", "--stop-time=300ns"])
        marker = "SIMPLE_AXI_VHDL_ALIGN_GUARD_PASS rejected=2 acks=2"
    else:
        obj = tmp_path / 'obj'
        commands = (["verilator", "--binary", "--timing", "-j", "1", "--Wno-fatal",
                     "--top-module", "tb", "--Mdir", str(obj), str(bench), str(adapter)],
                    [str(obj / 'Vtb')])
        marker = "SIMPLE_AXI_SV_ALIGN_GUARD_PASS rejected=2 acks=2"
    output = ''
    for index, command in enumerate(commands):
        run = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True,
                             timeout=120 if index == 0 else 30)
        (tmp_path / f'call{index}.log').write_text(
            f'argv={command!r}\nreturncode={run.returncode}\n{run.stdout}{run.stderr}')
        assert run.returncode == 0, (run.stdout + run.stderr)[-1800:]
        output += run.stdout + run.stderr
    assert marker in output
    assert hashlib.sha256(adapter.read_bytes()).hexdigest() == PINS[is_vhdl]

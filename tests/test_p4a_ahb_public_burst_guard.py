"""Selected generated AHB burst rejection and later SINGLE recovery."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from test_p1a_ahb_public_profile import render


ROOT = Path(__file__).resolve().parents[1]

SV_CORE = r"""
module fixture_core (
 input logic clk_i, rst_ni,
 output logic [31:0] HADDR, output logic [1:0] HTRANS,
 output logic HWRITE, output logic [2:0] HSIZE, HBURST,
 output logic [3:0] HPROT, output logic HMASTLOCK,
 output logic [31:0] HWDATA, input logic [31:0] HRDATA,
 input logic HREADY, input logic [1:0] HRESP
);
 integer phase = 0;
 assign HADDR = phase < 2 ? 32'h1040 : 32'h1080;
 assign HTRANS = rst_ni && (phase < 2 || phase == 3) ? 2'b10 : 2'b00;
 assign HBURST = phase < 2 ? 3'b001 : 3'b000;
 assign HWRITE = 0; assign HSIZE = 3'b010; assign HPROT = 0;
 assign HMASTLOCK = 0; assign HWDATA = 0;
 always @(posedge clk_i or negedge rst_ni) begin
   if (!rst_ni) phase <= 0;
   else case (phase)
     0: if (HRESP == 2'b01 && !HREADY) phase <= 1;
     1: if (HRESP == 2'b01 && HREADY) phase <= 2;
     2: begin
          if (HRESP != 0 || !HREADY) $fatal(1, "error did not clear");
          phase <= 3;
        end
     3: if (HREADY) phase <= 4;
     4: if (!HREADY) phase <= 5;
     5: if (HREADY) begin
          if (HRESP != 0 || HRDATA != 32'hA5C31D72)
            $fatal(1, "SINGLE response mismatch");
          phase <= 6;
        end
   endcase
 end
endmodule
"""

SV_BENCH = r"""
module tb;
 logic clk=0, rst_n=0, core_cyc, core_stb, core_we, core_ack=0;
 logic [3:0] core_sel;
 logic [31:0] core_addr, core_data_out;
 integer samples=0, acks=0;
 processorci_top dut(.sys_clk(clk),.rst_n(rst_n),
   .core_cyc(core_cyc),.core_stb(core_stb),.core_we(core_we),
   .core_sel(core_sel),.core_addr(core_addr),.core_data_out(core_data_out),
   .core_data_in(32'hA5C31D72),.core_ack(core_ack));
 always @(negedge clk) begin
   core_ack=0;
   if (rst_n && core_cyc && core_stb) begin
     if (dut.Processor.phase < 4 || core_we || core_addr!=32'h1080 ||
         core_sel!=4'hF) $fatal(1,"unexpected WB request");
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
   repeat (18) tick();
   if (dut.Processor.phase!=6 || samples!=3 || acks!=1 ||
       core_cyc || core_stb) $fatal(1,"rejection or recovery incomplete");
   $display("AHB_BURST_GUARD_SV_PASS samples=3 acks=1");
   $finish;
 end
 initial begin #300 $fatal(1,"bounded watchdog"); end
endmodule
"""

VHDL_CORE = r"""
library ieee;
use ieee.std_logic_1164.all;
entity fixture_core is
 port (clk_i, rst_ni : in std_logic;
 HADDR : out std_logic_vector(31 downto 0);
 HTRANS : out std_logic_vector(1 downto 0);
 HWRITE : out std_logic;
 HSIZE, HBURST : out std_logic_vector(2 downto 0);
 HPROT : out std_logic_vector(3 downto 0);
 HMASTLOCK : out std_logic;
 HWDATA : out std_logic_vector(31 downto 0);
 HRDATA : in std_logic_vector(31 downto 0);
 HREADY : in std_logic;
 HRESP : in std_logic_vector(1 downto 0));
end entity;
architecture rtl of fixture_core is
 signal phase : natural range 0 to 6 := 0;
begin
 HADDR <= x"00001040" when phase < 2 else x"00001080";
 HTRANS <= "10" when rst_ni = '1' and (phase < 2 or phase = 3) else "00";
 HBURST <= "001" when phase < 2 else "000";
 HWRITE <= '0'; HSIZE <= "010"; HPROT <= "0000";
 HMASTLOCK <= '0'; HWDATA <= (others => '0');
 process(clk_i, rst_ni) begin
   if rst_ni = '0' then phase <= 0;
   elsif rising_edge(clk_i) then
     case phase is
       when 0 => if HRESP = "01" and HREADY = '0' then
                   phase <= 1; report "AHB_ERROR_FIRST" severity note;
                 end if;
       when 1 => if HRESP = "01" and HREADY = '1' then
                   phase <= 2; report "AHB_ERROR_DONE" severity note;
                 end if;
       when 2 => assert HRESP = "00" and HREADY = '1'
                   report "error did not clear" severity failure;
                 phase <= 3;
       when 3 => if HREADY = '1' then phase <= 4; end if;
       when 4 => if HREADY = '0' then phase <= 5; end if;
       when 5 => if HREADY = '1' then
                   assert HRESP = "00" and HRDATA = x"A5C31D72"
                     report "SINGLE response mismatch" severity failure;
                   phase <= 6; report "AHB_SINGLE_RECOVERED" severity note;
                 end if;
       when others => null;
     end case;
   end if;
 end process;
end architecture;
"""

VHDL_BENCH = r"""
library ieee;
use ieee.std_logic_1164.all;
use std.env.all;
entity tb is end entity;
architecture sim of tb is
 signal clk : std_logic := '0'; signal rst_n : std_logic := '0';
 signal core_cyc, core_stb, core_we : std_logic;
 signal core_sel : std_logic_vector(3 downto 0);
 signal core_addr, core_data_out : std_logic_vector(31 downto 0);
 signal core_ack : std_logic := '0';
 signal samples, acks : natural := 0;
begin
 clk <= not clk after 5 ns;
 dut : entity work.processorci_top port map (
   sys_clk=>clk,rst_n=>rst_n,core_cyc=>core_cyc,core_stb=>core_stb,
   core_we=>core_we,core_sel=>core_sel,core_addr=>core_addr,
   core_data_out=>core_data_out,core_data_in=>x"A5C31D72",core_ack=>core_ack);
 sink : process
   variable count : natural := 0;
 begin
   wait until falling_edge(clk);
   core_ack <= '0';
   if rst_n='1' and core_cyc='1' and core_stb='1' then
     assert core_we='0' and core_addr=x"00001080" and core_sel=x"F"
       report "unexpected WB request" severity failure;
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
   wait for 190 ns;
   assert samples=3 and acks=1 and core_cyc='0' and core_stb='0'
     report "rejection or recovery incomplete" severity failure;
   report "AHB_BURST_GUARD_VHDL_PASS samples=3 acks=1" severity note;
   finish;
 end process;
 watchdog : process begin
   wait for 300 ns;
   assert false report "bounded watchdog" severity failure;
 end process;
end architecture;
"""


@pytest.mark.parametrize("vhdl", [False, True])
def test_selected_public_burst_rejection_and_single_recovery(vhdl, tmp_path):
    available = re.search(r"^MemAvailable:\s+(\d+)",
                          Path("/proc/meminfo").read_text(), re.M)
    assert available and int(available.group(1)) >= 12 * 1024 * 1024
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    core, _, wrapper = render(
        tmp_path / "generated", vhdl=vhdl,
        core_text=VHDL_CORE if vhdl else SV_CORE,
    )
    text = wrapper.read_text()
    assert text.count("SINGLE_ONLY_RUNTIME_GUARD") == 1
    bench = tmp_path / ("tb.vhd" if vhdl else "tb.sv")
    bench.write_text(VHDL_BENCH if vhdl else SV_BENCH)
    if vhdl:
        ghdl = shutil.which("ghdl")
        assert ghdl
        commands = [
            [ghdl, "-a", "--std=08", f"--workdir={tmp_path}",
             str(ROOT / "internal/ahblite_to_wishbone.vhd"),
             str(core), str(wrapper), str(bench)],
            [ghdl, "-e", "--std=08", f"--workdir={tmp_path}", "tb"],
            [ghdl, "-r", "--std=08", f"--workdir={tmp_path}", "tb",
             "--assert-level=error", "--stop-time=300ns"],
        ]
    else:
        verilator = shutil.which("verilator")
        assert verilator
        obj = tmp_path / "obj"
        commands = [
            [verilator, "--binary", "--timing", "--Wno-fatal", "-j", "1",
             "-DSIMULATION",
             "--top-module", "tb", "--Mdir", str(obj), str(bench),
             str(wrapper), str(core), str(ROOT / "internal/ahblite_to_wishbone.sv")],
            [str(obj / "Vtb")],
        ]
    outputs = []
    for command in commands:
        result = subprocess.run(command, cwd=tmp_path, capture_output=True,
                                text=True, timeout=120 if not vhdl else 30)
        outputs.append(result.stdout + result.stderr)
        assert result.returncode == 0, (command, outputs)
    output = outputs[-1]
    marker = ("AHB_BURST_GUARD_VHDL_PASS" if vhdl
              else "AHB_BURST_GUARD_SV_PASS")
    assert output.count(marker) == 1, output
    if vhdl:
        assert output.count("AHB_ERROR_FIRST") == 1, output
        assert output.count("AHB_ERROR_DONE") == 1, output
        assert output.count("AHB_SINGLE_RECOVERED") == 1, output

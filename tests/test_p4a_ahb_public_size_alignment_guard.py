"""Selected AHB invalid size/alignment rejection and valid byte recovery."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from test_p1a_ahb_public_profile import render
from test_p4a_ahb_public_burst_guard import (
    SV_BENCH as BASE_SV_BENCH,
    VHDL_BENCH as BASE_VHDL_BENCH,
)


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
 logic saw_wait = 0;
 assign HADDR = phase < 4 ? 32'h1041 : phase < 8 ? 32'h1043 :
                phase < 12 ? 32'h1040 : 32'h1083;
 assign HSIZE = phase < 4 ? 3'b010 : phase < 8 ? 3'b001 :
                phase < 12 ? 3'b011 : 3'b000;
 assign HTRANS = rst_ni && (phase == 0 || phase == 4 ||
                 phase == 8 || phase == 12) ? 2'b10 : 2'b00;
 assign HBURST = 3'b000;
 assign HWRITE = 0; assign HPROT = 0;
 assign HMASTLOCK = 0; assign HWDATA = 0;
 always @(posedge clk_i or negedge rst_ni) begin
   if (!rst_ni) begin phase <= 0; saw_wait <= 0; end
   else case (phase)
     0,4,8: if (HREADY && HRESP == 0) phase <= phase + 1;
     1,5,9: if (!HREADY && HRESP == 2'b01) phase <= phase + 1;
     2,6,10: if (HREADY && HRESP == 2'b01) phase <= phase + 1;
     3,7,11: begin
       if (!HREADY || HRESP != 0) $fatal(1,"error did not clear");
       phase <= phase + 1;
     end
     12: if (HREADY && HRESP == 0) phase <= 13;
     13: begin
       if (!HREADY) saw_wait <= 1;
       if (saw_wait && HREADY) begin
         if (HRESP != 0 || HRDATA != 32'hA5C31D72)
           $fatal(1,"valid byte recovery response mismatch");
         phase <= 15;
       end
     end
   endcase
 end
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
 signal phase : natural range 0 to 15 := 0;
 signal saw_wait : std_logic := '0';
begin
 HADDR <= x"00001041" when phase < 4 else
          x"00001043" when phase < 8 else
          x"00001040" when phase < 12 else x"00001083";
 HSIZE <= "010" when phase < 4 else "001" when phase < 8 else
          "011" when phase < 12 else "000";
 HTRANS <= "10" when rst_ni = '1' and
           (phase = 0 or phase = 4 or phase = 8 or phase = 12) else "00";
 HBURST <= "000"; HWRITE <= '0'; HPROT <= "0000";
 HMASTLOCK <= '0'; HWDATA <= (others => '0');
 process(clk_i, rst_ni) begin
   if rst_ni = '0' then phase <= 0; saw_wait <= '0';
   elsif rising_edge(clk_i) then
     case phase is
       when 0 | 4 | 8 =>
         if HREADY = '1' and HRESP = "00" then phase <= phase + 1; end if;
       when 1 | 5 | 9 =>
         if HREADY = '0' and HRESP = "01" then
           phase <= phase + 1;
           report "AHB_SIZE_ERROR_FIRST" severity note;
         end if;
       when 2 | 6 | 10 =>
         if HREADY = '1' and HRESP = "01" then
           phase <= phase + 1;
           report "AHB_SIZE_ERROR_DONE" severity note;
         end if;
       when 3 | 7 | 11 =>
         assert HREADY = '1' and HRESP = "00"
           report "error did not clear" severity failure;
         phase <= phase + 1;
       when 12 =>
         if HREADY = '1' and HRESP = "00" then phase <= 13; end if;
       when 13 =>
         if HREADY = '0' then saw_wait <= '1'; end if;
         if saw_wait = '1' and HREADY = '1' then
           assert HRESP = "00" and HRDATA = x"A5C31D72"
             report "valid byte recovery response mismatch" severity failure;
           phase <= 15;
           report "AHB_VALID_BYTE_RECOVERED" severity note;
         end if;
       when others => null;
     end case;
   end if;
 end process;
end architecture;
"""

SV_BENCH = (BASE_SV_BENCH
    .replace("dut.Processor.phase < 4", "dut.Processor.phase < 13")
    .replace("core_sel!=4'hF", "core_sel!=4'h8")
    .replace("repeat (18) tick();", "repeat (36) tick();")
    .replace("dut.Processor.phase!=6", "dut.Processor.phase!=15")
    .replace("AHB_BURST_GUARD_SV_PASS", "AHB_SIZE_GUARD_SV_PASS")
    .replace("#300 $fatal", "#500 $fatal"))
VHDL_BENCH = (BASE_VHDL_BENCH
    .replace('core_sel=x"F"', 'core_sel=x"8"')
    .replace("wait for 190 ns;", "wait for 370 ns;")
    .replace("AHB_BURST_GUARD_VHDL_PASS", "AHB_SIZE_GUARD_VHDL_PASS")
    .replace("wait for 300 ns;", "wait for 500 ns;"))
assert SV_BENCH != BASE_SV_BENCH and "phase!=15" in SV_BENCH
assert VHDL_BENCH != BASE_VHDL_BENCH and 'core_sel=x"8"' in VHDL_BENCH


@pytest.mark.parametrize("vhdl", [False, True])
def test_selected_public_size_alignment_rejection(vhdl, tmp_path):
    available = re.search(r"^MemAvailable:\s+(\d+)",
                          Path("/proc/meminfo").read_text(), re.M)
    assert available and int(available.group(1)) >= 12 * 1024 * 1024
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    core, _, wrapper = render(
        tmp_path / "generated", vhdl=vhdl,
        core_text=VHDL_CORE if vhdl else SV_CORE,
    )
    assert wrapper.read_text().count("SINGLE_ONLY_RUNTIME_GUARD") == 1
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
             "--assert-level=error", "--stop-time=500ns"],
        ]
    else:
        verilator = shutil.which("verilator")
        assert verilator
        obj = tmp_path / "obj"
        commands = [
            [verilator, "--binary", "--timing", "--Wno-fatal", "-j", "1",
             "-DSIMULATION", "--top-module", "tb", "--Mdir", str(obj),
             str(bench), str(wrapper), str(core),
             str(ROOT / "internal/ahblite_to_wishbone.sv")],
            [str(obj / "Vtb")],
        ]
    outputs = []
    for command in commands:
        result = subprocess.run(command, cwd=tmp_path, capture_output=True,
                                text=True, timeout=120 if not vhdl else 30)
        outputs.append(result.stdout + result.stderr)
        assert result.returncode == 0, (command, outputs)
    output = outputs[-1]
    marker = ("AHB_SIZE_GUARD_VHDL_PASS" if vhdl
              else "AHB_SIZE_GUARD_SV_PASS")
    assert output.count(marker) == 1, output
    if vhdl:
        assert output.count("AHB_SIZE_ERROR_FIRST") == 3, output
        assert output.count("AHB_SIZE_ERROR_DONE") == 3, output
        assert output.count("AHB_VALID_BYTE_RECOVERED") == 1, output

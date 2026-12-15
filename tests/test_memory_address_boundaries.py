"""64-bit and VHDL memory address boundaries."""

from __future__ import annotations

import hashlib
import shutil
import tempfile
import unittest
from pathlib import Path
from test_memory_response_delay import MEMORY_SV, _compile_testbench, _run_testbench
import subprocess


MEMORY_SHA256 = "eb742c59324e1ac6435ce8bc1cea5055eb83f79a443f65b7293c5fd82bc2ad4a"


TESTBENCH = r"""
module tb;
    logic clk = 0;
    always #5 clk = ~clk;
    logic cyc = 0, stb = 0, we = 0;
    logic [7:0] sel = 0;
    logic [31:0] addr = 0;
    logic [63:0] wdata = 0;
    logic [63:0] rdata;
    logic ack;

    Memory #(.DATA_WIDTH(64), .STRICT_ADDRESS_CHECKS(1'b1)) dut (
        .clk(clk), .cyc_i(cyc), .stb_i(stb), .we_i(we), .sel_i(sel),
        .addr_i(addr), .data_i(wdata), .data_o(rdata), .ack_o(ack)
    );

    task automatic write_beat(input logic [31:0] a,
                              input logic [7:0] mask,
                              input logic [63:0] value);
        @(negedge clk);
        addr = a; sel = mask; wdata = value; we = 1; cyc = 1; stb = 1;
        #1;
        if (ack !== 1'b1) $fatal(1, "missing zero-delay write ACK at %h", a);
        @(posedge clk);
        @(negedge clk);
        cyc = 0; stb = 0; we = 0;
        #1;
        if (ack !== 1'b0) $fatal(1, "ACK leaked after write");
    endtask

    task automatic read_beat(input logic [31:0] a,
                             input logic [63:0] expected);
        @(negedge clk);
        addr = a; sel = 8'hff; we = 0; cyc = 1; stb = 1;
        #1;
        if (ack !== 1'b1 || rdata !== expected)
            $fatal(1, "read mismatch at %h: ACK=%b data=%h expected=%h",
                   a, ack, rdata, expected);
        $display("READ:%08h,%016h", a, rdata);
        @(negedge clk);
        cyc = 0; stb = 0;
        #1;
        if (ack !== 1'b0) $fatal(1, "ACK leaked after read");
    endtask

    initial begin
        if ($test$plusargs("negative_range")) begin
            @(negedge clk);
            addr = 32'hffc; sel = 8'h01; wdata = 64'hdeadbeef;
            we = 1; cyc = 1; stb = 1;
            #1;
            if (ack !== 1'b0) $fatal(1, "invalid beat acknowledged");
            @(posedge clk);
            #1;
            $fatal(1, "RANGE_NOT_REJECTED");
        end else begin
            write_beat(32'hff4, 8'hff, 64'h1122334455667788);
            write_beat(32'hff8, 8'hf0, 64'haabbccddeeff0011);
            write_beat(32'hff8, 8'h03, 64'h0000000000009988);
            read_beat(32'hff4, 64'h1122998855667788);
            read_beat(32'hff8, 64'haabbccdd11229988);
            $display("END_BOUNDARY_PASS");
            $finish;
        end
    end

    initial begin
        #300;
        $fatal(1, "WATCHDOG_TIMEOUT");
    end
endmodule
"""


@unittest.skipUnless(shutil.which("verilator"), "Verilator unavailable")
class Memory64BitEndBoundaryTests(unittest.TestCase):
    def test_last_beat_masked_overlap_and_next_base_rejected(self) -> None:
        self.assertEqual(hashlib.sha256(MEMORY_SV.read_bytes()).hexdigest(), MEMORY_SHA256)
        with tempfile.TemporaryDirectory(prefix="memory-64bit-end-") as directory:
            root = Path(directory)
            executable = _compile_testbench(root, TESTBENCH)
            positive = _run_testbench(executable, root)
            self.assertEqual(positive.returncode, 0, positive.stdout + positive.stderr)
            self.assertIn("READ:00000ff4,1122998855667788", positive.stdout)
            self.assertIn("READ:00000ff8,aabbccdd11229988", positive.stdout)
            self.assertIn("END_BOUNDARY_PASS", positive.stdout)
            negative = _run_testbench(executable, root, "+negative_range")
            combined = negative.stdout + negative.stderr
            self.assertNotEqual(negative.returncode, 0, combined)
            self.assertIn("Memory: out-of-range 8-byte access at 0x00000ffc", combined)
            self.assertNotIn("RANGE_NOT_REJECTED", combined)
            self.assertNotIn("WATCHDOG_TIMEOUT", combined)
            self.assertNotIn("END_BOUNDARY_PASS", combined)


ROOT = Path(__file__).resolve().parents[1]


MEMORY = ROOT / "internal/memory.vhd"


BENCH = r"""
library ieee;
use ieee.std_logic_1164.all;

entity tb_memory_strict is
  generic (CASE_ID : natural := 0);
end entity;

architecture test of tb_memory_strict is
  signal clk    : std_logic := '0';
  signal cyc    : std_logic := '0';
  signal stb    : std_logic := '0';
  signal we     : std_logic := '0';
  signal addr   : std_logic_vector(31 downto 0) := (others => '0');
  signal wdata  : std_logic_vector(31 downto 0) := (others => '0');
  signal rdata  : std_logic_vector(31 downto 0);
  signal ack    : std_logic;
begin
  dut : entity work.Memory
    generic map (MEMORY_SIZE => 68, STRICT_ADDRESS_CHECKS => CASE_ID /= 0)
    port map (clk => clk, cyc_i => cyc, stb_i => stb, we_i => we,
              addr_i => addr, data_i => wdata, data_o => rdata, ack_o => ack);

  process
  begin
    if CASE_ID = 0 then
      -- Default keeps the historical low-bit truncation and combinational ACK.
      cyc <= '1'; stb <= '1'; we <= '1'; addr <= x"00000041";
      wdata <= x"12345678";
      wait for 1 ns;
      assert ack = '1' report "legacy ACK changed" severity failure;
      clk <= '1'; wait for 1 ns; clk <= '0';
      we <= '0'; addr <= x"00000040"; wait for 1 ns;
      assert rdata = x"12345678" report "legacy word index changed" severity failure;
      report "VHDL_MEMORY_LEGACY_DEFAULT_PASS" severity note;
    elsif CASE_ID = 1 then
      -- An invalid write withdrawn before the edge cannot ACK or mutate the
      -- last valid word. Strict mode still permits the last complete beat.
      cyc <= '1'; stb <= '1'; we <= '1'; addr <= x"00000041";
      wdata <= x"DEADBEEF";
      wait for 1 ns;
      assert ack = '0' report "invalid write ACK" severity failure;
      cyc <= '0'; stb <= '0'; we <= '0'; addr <= x"00000040";
      wait for 1 ns;
      cyc <= '1'; stb <= '1'; wait for 1 ns;
      assert ack = '1' and rdata = x"00000000"
        report "invalid write changed valid word" severity failure;
      we <= '1'; wdata <= x"A1B2C3D4"; wait for 1 ns;
      clk <= '1'; wait for 1 ns; clk <= '0';
      we <= '0'; wait for 1 ns;
      assert ack = '1' and rdata = x"A1B2C3D4"
        report "last strict word failed" severity failure;
      report "VHDL_MEMORY_STRICT_VALID_PASS" severity note;
    else
      cyc <= '1'; stb <= '1'; we <= '1'; wdata <= x"DEADBEEF";
      if CASE_ID = 2 then addr <= x"00000041";
      elsif CASE_ID = 3 then addr <= x"00000044";
      else addr <= x"FFFFFFFC"; end if;
      wait for 1 ns;
      assert ack = '0' report "invalid request ACK" severity failure;
      report "VHDL_MEMORY_INVALID_PRE_EDGE_OK" severity note;
      clk <= '1'; wait for 1 ns;
      assert false report "invalid request escaped strict assertion" severity failure;
    end if;
    wait;
  end process;
end architecture;
"""


def test_vhdl_strict_address_and_legacy_default(tmp_path):
    available_kib = next(int(line.split()[1]) for line in
                         Path("/proc/meminfo").read_text().splitlines()
                         if line.startswith("MemAvailable:"))
    assert available_kib >= 12 * 1024 * 1024
    assert shutil.disk_usage("/tmp").free >= 4 * 1024**3
    ghdl = shutil.which("ghdl")
    assert ghdl is not None
    bench = tmp_path / "tb_memory_strict.vhd"
    bench.write_text(BENCH)

    def run(*args):
        return subprocess.run([ghdl, *args], cwd=tmp_path, capture_output=True,
                              text=True, timeout=20)

    analyzed = run("-a", "--std=08", str(MEMORY), str(bench))
    assert analyzed.returncode == 0, analyzed.stderr
    elaborated = run("-e", "--std=08", "tb_memory_strict")
    assert elaborated.returncode == 0, elaborated.stderr
    for case, marker in ((0, "VHDL_MEMORY_LEGACY_DEFAULT_PASS"),
                         (1, "VHDL_MEMORY_STRICT_VALID_PASS")):
        result = run("-r", "--std=08", "tb_memory_strict", f"-gCASE_ID={case}",
                     "--assert-level=error", "--stop-time=20ns")
        assert result.returncode == 0, result.stdout + result.stderr
        assert marker in result.stdout
    for case, diagnostic in ((2, "misaligned byte address"),
                             (3, "out-of-range 4-byte access"),
                             (4, "out-of-range 4-byte access")):
        result = run("-r", "--std=08", "tb_memory_strict", f"-gCASE_ID={case}",
                     "--assert-level=error", "--stop-time=20ns")
        assert result.returncode != 0
        assert "VHDL_MEMORY_INVALID_PRE_EDGE_OK" in result.stdout
        assert diagnostic in result.stdout + result.stderr
        assert "invalid request escaped strict assertion" not in result.stdout

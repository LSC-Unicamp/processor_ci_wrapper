"""One bounded generated VHDL AXI4-Lite core-only compile probe."""

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from unittest import mock

import pytest

import main


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    "main.py": "0cdae95ff3c5a39be520548c0d291517bd0ef7b600799d6fe4af1d6ede906653",
    "core/make_wrapper.py": "522c30bad86476fcd88c756b37ee05f692249a0131653ccd2c2955c62137e2ca",
    "core/bus_defines.py": "e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5",
    "templates/wrapper_vhdl.j2": "178b0f999f5a27f5cd9e368e87213c6046af262292f263057f92342f59a5fdf3",
    "internal/axi4lite_to_wishbone.vhd": "e78076a481522858fe9cb8524c9b986d5eb802754333dee0cf6c713512e99c69",
}
PORTS = (
    "AWADDR", "AWPROT", "AWVALID", "AWREADY", "WDATA", "WSTRB",
    "WVALID", "WREADY", "BRESP", "BVALID", "BREADY", "ARADDR",
    "ARPROT", "ARVALID", "ARREADY", "RDATA", "RRESP", "RVALID",
    "RREADY",
)
CORE = """library ieee;
use ieee.std_logic_1164.all;

entity fixture_core is
  port (
    clk_i : in std_logic; rst_ni : in std_logic;
    AWADDR : out std_logic_vector(31 downto 0);
    AWPROT : out std_logic_vector(2 downto 0);
    AWVALID : out std_logic; AWREADY : in std_logic;
    WDATA : out std_logic_vector(31 downto 0);
    WSTRB : out std_logic_vector(3 downto 0);
    WVALID : out std_logic; WREADY : in std_logic;
    BRESP : in std_logic_vector(1 downto 0);
    BVALID : in std_logic; BREADY : out std_logic;
    ARADDR : out std_logic_vector(31 downto 0);
    ARPROT : out std_logic_vector(2 downto 0);
    ARVALID : out std_logic; ARREADY : in std_logic;
    RDATA : in std_logic_vector(31 downto 0);
    RRESP : in std_logic_vector(1 downto 0);
    RVALID : in std_logic; RREADY : out std_logic
  );
end entity;

architecture rtl of fixture_core is
begin
  AWADDR <= (others => '0'); AWPROT <= (others => '0'); AWVALID <= '0';
  WDATA <= (others => '0'); WSTRB <= (others => '0'); WVALID <= '0';
  BREADY <= '0'; ARADDR <= (others => '0'); ARPROT <= (others => '0');
  ARVALID <= '0'; RREADY <= '0';
end architecture;
"""
BENCH = """library ieee;
use ieee.std_logic_1164.all;
use std.env.all;

entity tb is end entity;
architecture sim of tb is
  signal clk : std_logic := '0';
  signal rst_n : std_logic := '0';
  signal core_cyc, core_stb, core_we : std_logic;
  signal core_sel : std_logic_vector(3 downto 0);
  signal core_addr, core_data_out : std_logic_vector(31 downto 0);
begin
  dut : entity work.processorci_top
    port map (
      sys_clk => clk, rst_n => rst_n,
      core_cyc => core_cyc, core_stb => core_stb, core_we => core_we,
      core_sel => core_sel, core_addr => core_addr,
      core_data_out => core_data_out,
      core_data_in => (others => '0'), core_ack => '0'
    );
  process
  begin
    wait for 2 ns; rst_n <= '1';
    wait for 2 ns; clk <= '1';
    wait for 2 ns; clk <= '0';
    wait for 2 ns;
    assert core_cyc = '0' and core_stb = '0'
      report "idle core started a transfer" severity failure;
    report "GENERATED_VHDL_CORE_SMOKE_PASS" severity note;
    finish;
  end process;
end architecture;
"""


def _scratch_bytes(path):
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())

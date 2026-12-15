"""One bounded generated 32-bit SV AXI4-Lite dual-memory smoke probe."""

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
    "templates/wrapper_sv.j2": "dcec084933aec5fc3702c62f8e3cc2d21930a48ba5c4404b00bbb1751762a64e",
    "internal/axi4lite_to_wishbone.sv": "0299553c5a0c6541094b4519e1a7b06b793638bf9e5af0c03500a74080a07238",
}
CHANNELS = (
    "AWADDR", "AWPROT", "AWVALID", "AWREADY", "WDATA", "WSTRB",
    "WVALID", "WREADY", "BRESP", "BVALID", "BREADY", "ARADDR",
    "ARPROT", "ARVALID", "ARREADY", "RDATA", "RRESP", "RVALID",
    "RREADY",
)
CORE = """module fixture_core (
  input logic clk_i, input logic rst_ni,
  output logic [31:0] AWADDR, output logic [2:0] AWPROT,
  output logic AWVALID, input logic AWREADY,
  output logic [31:0] WDATA, output logic [3:0] WSTRB,
  output logic WVALID, input logic WREADY,
  input logic [1:0] BRESP, input logic BVALID, output logic BREADY,
  output logic [31:0] ARADDR, output logic [2:0] ARPROT,
  output logic ARVALID, input logic ARREADY,
  input logic [31:0] RDATA, input logic [1:0] RRESP,
  input logic RVALID, output logic RREADY,
  output logic [31:0] DATA_AWADDR, output logic [2:0] DATA_AWPROT,
  output logic DATA_AWVALID, input logic DATA_AWREADY,
  output logic [31:0] DATA_WDATA, output logic [3:0] DATA_WSTRB,
  output logic DATA_WVALID, input logic DATA_WREADY,
  input logic [1:0] DATA_BRESP, input logic DATA_BVALID,
  output logic DATA_BREADY,
  output logic [31:0] DATA_ARADDR, output logic [2:0] DATA_ARPROT,
  output logic DATA_ARVALID, input logic DATA_ARREADY,
  input logic [31:0] DATA_RDATA, input logic [1:0] DATA_RRESP,
  input logic DATA_RVALID, output logic DATA_RREADY
);
  assign {AWADDR, AWPROT, AWVALID, WDATA, WSTRB, WVALID,
          BREADY, ARADDR, ARPROT, ARVALID, RREADY,
          DATA_AWADDR, DATA_AWPROT, DATA_AWVALID, DATA_WDATA,
          DATA_WSTRB, DATA_WVALID, DATA_BREADY, DATA_ARADDR,
          DATA_ARPROT, DATA_ARVALID, DATA_RREADY} = '0;
endmodule
"""
BENCH = """module tb;
  logic clk = 0;
  logic rst_n = 0;
  logic core_cyc, core_stb, core_we;
  logic [3:0] core_sel;
  logic [31:0] core_addr, core_data_out;
  logic data_mem_cyc, data_mem_stb, data_mem_we;
  logic [3:0] data_mem_sel;
  logic [31:0] data_mem_addr, data_mem_data_out;
  processorci_top dut (
    .sys_clk(clk), .rst_n(rst_n), .core_cyc(core_cyc),
    .core_stb(core_stb), .core_we(core_we), .core_sel(core_sel),
    .core_addr(core_addr), .core_data_out(core_data_out),
    .core_data_in(32'b0), .core_ack(1'b0),
    .data_mem_cyc(data_mem_cyc), .data_mem_stb(data_mem_stb),
    .data_mem_we(data_mem_we), .data_mem_sel(data_mem_sel),
    .data_mem_addr(data_mem_addr), .data_mem_data_out(data_mem_data_out),
    .data_mem_data_in(32'b0), .data_mem_ack(1'b0)
  );
  initial begin
    #2 rst_n = 1;
    #2 clk = 1;
    #2 clk = 0;
    #2;
    if (core_cyc || core_stb || data_mem_cyc || data_mem_stb)
      $fatal(1, "idle processor started a transfer");
    $display("GENERATED_DUAL_SMOKE_PASS");
    $finish;
  end
  initial begin #30 $fatal(1, "watchdog"); end
endmodule
"""


def _scratch_bytes(path):
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())

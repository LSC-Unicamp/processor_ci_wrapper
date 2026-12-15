"""Concurrent same-address core write and data read on selected SV dual route."""

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import main
from test_p4a_axi4lite_public_sv_dual_active import PORTS
from test_p4a_axi4lite_public_sv_dual_same_address import (
    replace_once, same_address_bench, same_address_core,
)
from test_p4a_axi4lite_public_sv_dual_optin import test_dual_false_matches_omitted_bytes


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    'main.py': '0cdae95ff3c5a39be520548c0d291517bd0ef7b600799d6fe4af1d6ede906653',
    'core/make_wrapper.py': '522c30bad86476fcd88c756b37ee05f692249a0131653ccd2c2955c62137e2ca',
    'core/bus_defines.py': 'e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5',
    'templates/wrapper_sv.j2': 'dcec084933aec5fc3702c62f8e3cc2d21930a48ba5c4404b00bbb1751762a64e',
    'internal/axi4lite_to_wishbone.sv': '0299553c5a0c6541094b4519e1a7b06b793638bf9e5af0c03500a74080a07238',
    'tests/test_p4a_axi4lite_public_sv_dual_same_address.py':
        '552f3387e3d9df67cb1c9a6d400095ac190f758655e3154366aabc68ceb6d6fa',
}


def write_read_core() -> str:
    source = same_address_core()
    for old, new in (
        ('int data_aw = 0, data_w = 0, data_b = 0;', 'int data_ar = 0, data_r = 0;'),
        ('assign DATA_AWVALID = (data_phase == 0);', 'assign DATA_AWVALID = 0;'),
        ('assign DATA_WVALID = (data_phase == 1);', 'assign DATA_WVALID = 0;'),
        ('assign DATA_BREADY = (data_phase == 4);', 'assign DATA_BREADY = 0;'),
        ('assign DATA_ARADDR = 0;', "assign DATA_ARADDR = 32'h00001040;"),
        ('assign DATA_ARVALID = 0;', 'assign DATA_ARVALID = (data_phase == 0);'),
        ('assign DATA_RREADY = 0;', 'assign DATA_RREADY = (data_phase == 3);'),
        ('data_aw <= 0; data_w <= 0; data_b <= 0;', 'data_ar <= 0; data_r <= 0;'),
    ):
        source = replace_once(source, old, new)
    old_monitor = '''      if (DATA_AWVALID && DATA_AWREADY) begin
        if (data_aw != 0) $fatal(1, "duplicate data AW");
        data_aw <= data_aw + 1;
      end
      if (DATA_WVALID && DATA_WREADY) begin
        if (data_w != 0) $fatal(1, "duplicate data W");
        data_w <= data_w + 1;
      end
      if (DATA_BVALID && DATA_BREADY) begin
        if (data_b != 0 || DATA_BRESP != 0) $fatal(1, "data B mismatch");
        data_b <= data_b + 1;
      end'''
    new_monitor = '''      if (DATA_ARVALID && DATA_ARREADY) begin
        if (data_ar != 0) $fatal(1, "duplicate data AR");
        data_ar <= data_ar + 1;
      end
      if (DATA_RVALID && DATA_RREADY) begin
        if (data_r != 0 || DATA_RRESP != 0 || DATA_RDATA != 32'hCAFEBABE)
          $fatal(1, "data R handshake mismatch");
        data_r <= data_r + 1;
      end'''
    source = replace_once(source, old_monitor, new_monitor)
    start = source.index('      if (data_phase == 0 && DATA_AWREADY)')
    end = source.index('      if (core_phase == 5 && data_phase == 5', start)
    new_progress = '''      if (data_phase == 0 && DATA_ARREADY) data_phase <= 1;
      else if (data_phase == 1 && DATA_RVALID) begin
        if (DATA_RRESP != 0 || DATA_RDATA != 32'hCAFEBABE)
          $fatal(1, "data R response mismatch");
        data_hold <= 0; data_phase <= 2;
      end else if (data_phase == 2) begin
        if (!DATA_RVALID || DATA_RRESP != 0 || DATA_RDATA != 32'hCAFEBABE)
          $fatal(1, "data R not held");
        if (data_hold == 2) data_phase <= 3;
        else data_hold <= data_hold + 1;
      end else if (data_phase == 3 && DATA_RVALID && DATA_RREADY)
        data_phase <= 4;
'''
    source = source[:start] + new_progress + source[end:]
    source = replace_once(source, 'core_phase == 5 && data_phase == 5',
                          'core_phase == 5 && data_phase == 4')
    source = replace_once(source, 'data_aw != 1 || data_w != 1 || data_b != 1',
                          'data_ar != 1 || data_r != 1')
    source = replace_once(source,
                          'DUAL_SAME_ADDRESS_PROCESSOR_DONE core=1/1/1 data=1/1/1',
                          'DUAL_WRITE_READ_PROCESSOR_DONE core_aw/w/b=1/1/1 data_ar/r=1/1')
    return source


def write_read_bench() -> str:
    source = same_address_bench()
    source = replace_once(source, '  int core_samples = 0, data_samples = 0;',
                          "  logic [31:0] data_read_word = 0;\n"
                          '  int core_samples = 0, data_samples = 0;')
    source = replace_once(source, ".data_mem_data_in(32'h0), .data_mem_ack(data_mem_ack)",
                          '.data_mem_data_in(data_read_word), .data_mem_ack(data_mem_ack)')
    source = replace_once(source,
        "if (data_requests != 0 || !data_mem_we || data_mem_addr != 32'h1040 ||\n"
        "              data_mem_data_out != 32'h89ABCDEF || data_mem_sel != 4'h5)",
        "if (data_requests != 0 || data_mem_we || data_mem_addr != 32'h1040 ||\n"
        "              data_mem_sel != 4'h0)")
    source = replace_once(source, 'if (data_samples == 4) data_mem_ack <= 1;',
                          "if (data_samples == 4) begin\n"
                          "          data_read_word <= 32'hCAFEBABE;\n"
                          '          data_mem_ack <= 1;\n'
                          '        end')
    source = replace_once(source, 'DUAL_SAME_ADDRESS_SINK_PASS core=1/1 data=1/1 overlap=1',
                          'DUAL_WRITE_READ_SINK_PASS core_write=1/1 data_read=1/1 overlap=1')
    return source

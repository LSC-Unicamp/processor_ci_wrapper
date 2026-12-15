"""Selected dual SV AXI4-Lite same-address role isolation with held responses."""

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import main
from test_p4a_axi4lite_public_sv_dual_active import (BENCH, CORE, PINS, PORTS)
from test_p4a_axi4lite_public_sv_dual_optin import test_dual_false_matches_omitted_bytes


ROOT = Path(__file__).resolve().parents[1]
ACTIVE_TEST_SHA256 = '012438cef43616327d06c5c9f4469882ae0820061ad614c75bedeae005de2f29'


def replace_once(source: str, old: str, new: str) -> str:
    assert source.count(old) == 1, old
    return source.replace(old, new, 1)


def same_address_core() -> str:
    source = CORE
    source = replace_once(source, "assign DATA_AWADDR = 32'h00002080;",
                          "assign DATA_AWADDR = 32'h00001040;")
    source = replace_once(source, '  bit reported = 0;',
                          '  int core_hold = 0, data_hold = 0;\n  bit reported = 0;')
    source = replace_once(source, 'assign BREADY = (core_phase == 2);',
                          'assign BREADY = (core_phase == 4);')
    source = replace_once(source, 'assign DATA_BREADY = (data_phase == 2);',
                          'assign DATA_BREADY = (data_phase == 4);')
    source = replace_once(source, 'core_phase <= 0; data_phase <= 0;',
                          'core_phase <= 0; data_phase <= 0;\n'
                          '      core_hold <= 0; data_hold <= 0;')
    source = replace_once(source,
        'else if (core_phase == 2 && BVALID) core_phase <= 3;',
        'else if (core_phase == 2 && BVALID) begin\n'
        '        if (BRESP != 0) $fatal(1, "core B response mismatch");\n'
        '        core_hold <= 0; core_phase <= 3;\n'
        '      end else if (core_phase == 3) begin\n'
        '        if (!BVALID || BRESP != 0) $fatal(1, "core B not held");\n'
        '        if (core_hold == 2) core_phase <= 4;\n'
        '        else core_hold <= core_hold + 1;\n'
        '      end else if (core_phase == 4 && BVALID && BREADY) core_phase <= 5;')
    source = replace_once(source,
        'else if (data_phase == 2 && DATA_BVALID) data_phase <= 3;',
        'else if (data_phase == 2 && DATA_BVALID) begin\n'
        '        if (DATA_BRESP != 0) $fatal(1, "data B response mismatch");\n'
        '        data_hold <= 0; data_phase <= 3;\n'
        '      end else if (data_phase == 3) begin\n'
        '        if (!DATA_BVALID || DATA_BRESP != 0) $fatal(1, "data B not held");\n'
        '        if (data_hold == 2) data_phase <= 4;\n'
        '        else data_hold <= data_hold + 1;\n'
        '      end else if (data_phase == 4 && DATA_BVALID && DATA_BREADY) data_phase <= 5;')
    source = replace_once(source, 'if (core_phase == 3 && data_phase == 3 && !reported)',
                          'if (core_phase == 5 && data_phase == 5 && !reported)')
    source = replace_once(source, 'DUAL_PROCESSOR_DONE core=1/1/1 data=1/1/1',
                          'DUAL_SAME_ADDRESS_PROCESSOR_DONE core=1/1/1 data=1/1/1')
    return source


def same_address_bench() -> str:
    source = BENCH
    source = replace_once(source, "data_mem_addr != 32'h2080",
                          "data_mem_addr != 32'h1040")
    source = replace_once(source, '  int core_acks = 0, data_acks = 0;',
                          '  int core_acks = 0, data_acks = 0;\n  bit overlapped = 0;')
    source = replace_once(source, '      core_ack <= 0; data_mem_ack <= 0;\n    end else begin',
                          '      core_ack <= 0; data_mem_ack <= 0;\n'
                          '      overlapped = 0;\n    end else begin')
    source = replace_once(source, '      core_ack <= 0; data_mem_ack <= 0;\n      if (core_cyc',
                          '      core_ack <= 0; data_mem_ack <= 0;\n'
                          '      if (core_cyc && core_stb && data_mem_cyc && data_mem_stb)\n'
                          '        overlapped = 1;\n      if (core_cyc')
    source = replace_once(source, 'if (data_samples > 2)', 'if (data_samples > 4)')
    source = replace_once(source, 'if (data_samples == 2) data_mem_ack <= 1;',
                          'if (data_samples == 4) data_mem_ack <= 1;')
    source = replace_once(source, 'core_acks != 1 || data_acks != 1 ||',
                          'core_acks != 1 || data_acks != 1 || !overlapped ||')
    source = replace_once(source, 'DUAL_SINK_PASS core=1/1 data=1/1',
                          'DUAL_SAME_ADDRESS_SINK_PASS core=1/1 data=1/1 overlap=1')
    return source

"""Selected public VHDL dual error ACKs, with independent role sinks."""

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import main
from test_p4a_axi4lite_generated_vhdl_core_smoke import PORTS
from test_p4a_axi4lite_public_vhdl_dual_active import active_bench, active_core, replace_once
from test_p4a_axi4lite_public_vhdl_dual_optin import DATA_PORTS, _render


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    'main.py': '0cdae95ff3c5a39be520548c0d291517bd0ef7b600799d6fe4af1d6ede906653',
    'core/make_wrapper.py': '522c30bad86476fcd88c756b37ee05f692249a0131653ccd2c2955c62137e2ca',
    'core/bus_defines.py': 'e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5',
    'internal/axi4lite_to_wishbone.vhd': 'e78076a481522858fe9cb8524c9b986d5eb802754333dee0cf6c713512e99c69',
    'templates/wrapper_vhdl.j2': '178b0f999f5a27f5cd9e368e87213c6046af262292f263057f92342f59a5fdf3',
    'tests/test_p4a_axi4lite_public_vhdl_dual_active.py': 'e58b8ac1a08ffaf02e9847a722e6fc085d0c3aa5dde27400ccf69f93afe7eb63',
}


def error_core() -> str:
    text = active_core()
    for old, new in (
        ('assert BRESP = "00"', 'assert BRESP = "10"'),
        ('and BRESP = "00"', 'and BRESP = "10"'),
        ('and RRESP = "00"', 'and RRESP = "10"'),
        ('DATA_RRESP = "00"', 'DATA_RRESP = "10"'),
    ):
        assert old in text
        text = text.replace(old, new)
    return text


def error_bench() -> str:
    text = active_bench()
    text = replace_once(text, "signal core_ack : std_logic := '0';",
                        "signal core_ack : std_logic := '0';\n  signal core_err : std_logic := '0';")
    text = replace_once(text, "signal data_mem_ack : std_logic := '0';",
                        "signal data_mem_ack : std_logic := '0';\n  signal data_mem_err : std_logic := '0';")
    text = replace_once(text, 'core_ack => core_ack,', 'core_ack => core_ack, core_err => core_err,')
    text = replace_once(text, 'data_mem_ack => data_mem_ack',
                        'data_mem_ack => data_mem_ack, data_mem_err => data_mem_err')
    assert text.count("core_ack <= '0';") == 2
    text = text.replace("core_ack <= '0';", "core_ack <= '0'; core_err <= '0';")
    text = replace_once(text, "core_ack <= '1';", "core_ack <= '1'; core_err <= '1';")
    assert text.count("data_mem_ack <= '0';") == 2
    text = text.replace("data_mem_ack <= '0';", "data_mem_ack <= '0'; data_mem_err <= '0';")
    text = replace_once(text, "data_mem_ack <= '1';", "data_mem_ack <= '1'; data_mem_err <= '1';")
    text = replace_once(text, 'GENERATED_VHDL_DUAL_ACTIVE_PASS',
                        'GENERATED_VHDL_DUAL_ERROR_PASS')
    return text


def test_true_only_error_ports_and_legacy_bytes(tmp_path: Path):
    base = {'bus_type': 'AXI-Lite', 'memory_interface': 'Dual'}
    omitted = _render(tmp_path / 'omitted', base)
    explicit_false = _render(tmp_path / 'false', {**base, 'decoupled_write_opt_in': False})
    selected = _render(tmp_path / 'selected', {**base, 'decoupled_write_opt_in': True}).decode()
    assert omitted == explicit_false
    assert b'core_err' not in omitted and b'data_mem_err' not in omitted
    assert selected.count('wb_err_i => core_err') == 1
    assert selected.count('wb_err_i => data_mem_err') == 1
    assert re.search(r'core_err\s+: in\s+std_logic', selected)
    assert re.search(r'data_mem_err\s+: in\s+std_logic', selected)
    assert re.search(r"core_err\s+: in\s+std_logic := '0'", selected)
    assert re.search(r"data_mem_err\s+: in\s+std_logic := '0'", selected)
    core, bench = error_core(), error_bench()
    assert core.count('BRESP = "10"') == 2
    assert core.count('RRESP = "10"') == 3
    assert 'core_err => core_err' in bench and 'data_mem_err => data_mem_err' in bench

"""Pinned public generated simple SV AXI4 accepted-handshake core profile."""

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import pytest

import main
from test_p4a_axi4lite_public_sv_core_optin_read_after_write import CORE


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / 'internal/axi4_to_wishbone.sv'
PINS = {
    'main.py': '0990e206372ad2f83530ccbe75ff3b3bd6519ad6a46e82e3e217f9e534b4c56b',
    'core/make_wrapper.py': '0548842290cf3d816d93c11118f42b7f8ecc4aa71779cde0a7e5e46cea52e99e',
    'internal/axi4_to_wishbone.sv': 'c882acb3ef8e5d0188de4fc14c2272b6c3b3d315f0447317f014988e0c5d1fdc',
    'tests/test_p4a_axi4lite_public_sv_core_optin_read_after_write.py':
        'f389b084ce9b4f6a8f78da4619e5cfaa0291b279a76605641de60217597e3755',
}
CHANNELS = ('AWID', 'AWADDR', 'AWVALID', 'AWREADY', 'WDATA', 'WSTRB',
            'WVALID', 'WREADY', 'BID', 'BRESP', 'BVALID', 'BREADY',
            'ARID', 'ARADDR', 'ARVALID', 'ARREADY', 'RID', 'RDATA',
            'RRESP', 'RVALID', 'RREADY')


def source_core() -> str:
    source = CORE.replace('output logic [2:0] AWPROT,', 'output logic [3:0] AWID,')
    source = source.replace('output logic [2:0] ARPROT,', 'output logic [3:0] ARID,')
    source = source.replace('input logic [1:0] BRESP,',
                            'input logic [3:0] BID, input logic [1:0] BRESP,')
    source = source.replace('input logic [31:0] RDATA,',
                            'input logic [3:0] RID, input logic [31:0] RDATA,')
    source = source.replace('assign AWPROT = 0;', "assign AWID = 4'h5;")
    source = source.replace('assign ARPROT = 0;', "assign ARID = 4'h3;")
    source = source.replace("assign ARADDR = 32'h00002084;",
                            "assign ARADDR = 32'h00001040;")
    for name in sorted(CHANNELS, key=len, reverse=True):
        source = re.sub(rf'\b{name}\b', f'AXI_{name}', source)
    return source


def source_bench() -> str:
    return (ROOT / 'core/fixtures/p2c_simple_axi4_single_tb.sv').read_text()


def render(root: Path, selection: object, *, core_override=None, mapping_override=None):
    src, cfg, out = (root / name for name in ('source', 'config', 'output'))
    src.mkdir(parents=True)
    cfg.mkdir()
    core = src / 'core.sv'
    core.write_text(core_override if core_override is not None else source_core())
    interface = {'bus_type': 'AXI', 'memory_interface': 'Single'}
    if selection is not None:
        interface['accepted_handshake_opt_in'] = selection
        if selection is True:
            interface['axi4_capability_profile'] = 'simple32-id4-onebeat-okay-v1'
    (cfg / 'fixture.json').write_text(json.dumps({
        'files': ['core.sv'], 'top_module': 'fixture_core',
        'interface': interface,
        'connections': (mapping_override if mapping_override is not None else
                        {f'AXI_{name}': f'AXI_{name}' for name in CHANNELS}),
    }))
    with mock.patch.object(main, 'process_verilog', return_value=(
            core.read_text(), [], [], [str(core)])), \
            mock.patch.object(main, 'simulate_to_check') as validator:
        main.build_wrapper(str(cfg), 'fixture', 10, 'unused', str(src),
                           str(out), False, False)
    validator.assert_called_once()
    return core, out / 'fixture.sv'

"""Pinned generated simple SV AXI4 Dual accepted-handshake selection."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import pytest

import main
from test_p4a_axi4lite_public_sv_dual_write_read import write_read_bench, write_read_core


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / 'internal/axi4_to_wishbone.sv'
CORE_CHANNELS = ('AWID', 'AWADDR', 'AWVALID', 'AWREADY', 'WDATA', 'WSTRB',
                 'WVALID', 'WREADY', 'BID', 'BRESP', 'BVALID', 'BREADY',
                 'ARID', 'ARADDR', 'ARVALID', 'ARREADY', 'RID', 'RDATA',
                 'RRESP', 'RVALID', 'RREADY')
FEEDBACK = ('AWREADY', 'WREADY', 'BID', 'BRESP', 'BVALID',
            'ARREADY', 'RID', 'RDATA', 'RRESP', 'RVALID')
PINS = {
    'main.py': '3fbe6817c18f9f367cbd1a935114f12ebea7e5952823074fd67962edca16c4b4',
    'core/make_wrapper.py': '522c30bad86476fcd88c756b37ee05f692249a0131653ccd2c2955c62137e2ca',
    'core/bus_defines.py': 'e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5',
    'internal/axi4_to_wishbone.sv':
        '38a177241810e0a5bf231b3128834aff6315f396408e19fd1c350730c431255d',
    'templates/wrapper_sv.j2': 'dcec084933aec5fc3702c62f8e3cc2d21930a48ba5c4404b00bbb1751762a64e',
    'tests/test_p4a_axi4lite_public_sv_dual_write_read.py':
        '719639e17eed5474fa73fa82b6887f229d6c3e9c84eb269ffc1f979d9ed089e8',
    'tests/test_p4a_simple_sv_public_accepted.py':
        '264d196165944f9ab290dca6eff52ce724e651cc07d60d6035215be7047531b6',
}
RECEIPT_SHA = {
    'first': 'c55867176977490259cc9c28b9ce67b7f50a516e25cc1b47ad19937ad22e356d',
    'retry': 'fd3e2dad62815bd315282f04617c7155fbff55d4b9bbfdcd4addf8157492dbf8',
}


def _replace_once(source: str, old: str, new: str) -> str:
    assert source.count(old) == 1, old
    return source.replace(old, new, 1)


def source_core() -> str:
    source = write_read_core()
    for old, new in (
        ('output logic [2:0] AWPROT,', 'output logic [3:0] AWID,'),
        ('output logic [2:0] ARPROT,', 'output logic [3:0] ARID,'),
        ('input logic [1:0] BRESP,', 'input logic [3:0] BID, input logic [1:0] BRESP,'),
        ('input logic [31:0] RDATA,', 'input logic [3:0] RID, input logic [31:0] RDATA,'),
        ('output logic [2:0] DATA_AWPROT,', 'output logic [3:0] DATA_AWID,'),
        ('output logic [2:0] DATA_ARPROT,', 'output logic [3:0] DATA_ARID,'),
        ('input logic [1:0] DATA_BRESP,',
         'input logic [3:0] DATA_BID, input logic [1:0] DATA_BRESP,'),
        ('input logic [31:0] DATA_RDATA,',
         'input logic [3:0] DATA_RID, input logic [31:0] DATA_RDATA,'),
        ('assign AWPROT = 0;', "assign AWID = 4'h5;"),
        ('assign ARPROT = 0;', "assign ARID = 4'h1;"),
        ('assign DATA_AWPROT = 0;', "assign DATA_AWID = 4'h2;"),
        ('assign DATA_ARPROT = 0;', "assign DATA_ARID = 4'h3;"),
        ('core_b != 0 || BRESP != 0', "core_b != 0 || BID != 4'h5 || BRESP != 0"),
        ('data_r != 0 || DATA_RRESP != 0',
         "data_r != 0 || DATA_RID != 4'h3 || DATA_RRESP != 0"),
    ):
        source = _replace_once(source, old, new)
    for name in sorted(CORE_CHANNELS, key=len, reverse=True):
        source = re.sub(rf'\bDATA_{name}\b', f'DATA_AXI_{name}', source)
        source = re.sub(rf'\b{name}\b', f'AXI_{name}', source)
    assert 'AWPROT' not in source and 'ARPROT' not in source
    return source


def source_bench() -> str:
    source = write_read_bench()
    source = _replace_once(source,
                           'if (core_requests != 0 || !core_we || core_addr',
                           'if (dut.Processor.core_aw != 1 || dut.Processor.core_w != 1 ||\n'
                           '              core_requests != 0 || !core_we || core_addr')
    source = _replace_once(source,
                           'if (data_requests != 0 || data_mem_we || data_mem_addr',
                           'if (dut.Processor.data_ar != 1 ||\n'
                           '              data_requests != 0 || data_mem_we || data_mem_addr')
    return source.replace('DUAL_WRITE_READ_PROCESSOR_DONE',
                          'SIMPLE_AXI_DUAL_PROCESSOR_DONE').replace(
                          'DUAL_WRITE_READ_SINK_PASS', 'SIMPLE_AXI_DUAL_SINK_PASS')


def render(root: Path, selection: object, *, core_override: str | None = None,
           mapping_override: dict[str, str] | None = None) -> tuple[Path, Path]:
    source_dir, config_dir, output_dir = (root / name for name in
                                           ('source', 'config', 'output'))
    source_dir.mkdir(parents=True)
    config_dir.mkdir()
    core = source_dir / 'core.sv'
    core.write_text(core_override if core_override is not None else source_core())
    interface = {'bus_type': 'AXI', 'memory_interface': 'Dual'}
    if selection is not None:
        interface['accepted_handshake_opt_in'] = selection
        if selection is True:
            interface['axi4_capability_profile'] = 'simple32-id4-onebeat-okay-v1'
    mapping = {f'AXI_{name}': f'AXI_{name}' for name in CORE_CHANNELS}
    mapping.update({f'DATA_AXI_{name}': f'DATA_AXI_{name}' for name in CORE_CHANNELS})
    config = {'files': ['core.sv'], 'top_module': 'fixture_core',
              'interface': interface,
              'connections': mapping_override if mapping_override is not None else mapping}
    (config_dir / 'fixture.json').write_text(json.dumps(config))
    with mock.patch.object(main, 'process_verilog', return_value=(
            core.read_text(), [], [], [str(core)])), \
            mock.patch.object(main, 'simulate_to_check') as validator:
        main.build_wrapper(str(config_dir), 'fixture', 10, 'unused',
                           str(source_dir), str(output_dir), False, False)
    validator.assert_called_once()
    return core, output_dir / 'fixture.sv'


def test_selected_dual_source_and_fail_closed_controls(tmp_path: Path):
    for name, expected in PINS.items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, name
    omitted_core, omitted = render(tmp_path / 'omitted', None)
    _, false = render(tmp_path / 'false', False)
    selected_core, selected = render(tmp_path / 'selected', True)
    assert omitted.read_bytes() == false.read_bytes()
    assert omitted_core.read_bytes() == selected_core.read_bytes()
    text = selected.read_text()
    assert text.count('.ACCEPTED_HANDSHAKE_OPT_IN (1)') == 2
    assert '.WB_ACK               (core_ack),' not in text
    assert '.WB_ACK               (data_mem_ack),' not in text
    instance = text.split('fixture_core Processor (', 1)[1].split(');', 1)[0]
    for prefix in ('AXI_', 'DATA_AXI_'):
        for name in FEEDBACK:
            signal = prefix + name
            assert re.search(rf'\.{signal}\s+\({signal}\)', instance), signal

    base = {'files': ['core.sv'], 'interface': {
        'bus_type': 'AXI', 'memory_interface': 'Dual'}}
    for interface, reason in (
        ({'bus_type': 'AXI-Lite', 'memory_interface': 'Dual',
          'accepted_handshake_opt_in': True}, 'requires SV or VHDL AXI'),
        ({'bus_type': 'AXI', 'accepted_handshake_opt_in': True},
         'complete authored interface'),
        ({'bus_type': 'AXI', 'memory_interface': 'Dual',
          'accepted_handshake_opt_in': 1}, 'JSON Boolean'),
    ):
        with pytest.raises(ValueError, match=reason):
            main._preflight_accepted_handshake_opt_in(
                {**base, 'interface': interface}, False, True)
    with pytest.raises(ValueError, match='selected interface'):
        main._preflight_accepted_handshake_opt_in(
            {**base, 'accepted_handshake_opt_in': True}, False, True)
    with pytest.raises(ValueError, match='unsupported for overlay or typed'):
        main._preflight_accepted_handshake_opt_in(
            {**base, 'interface': {**base['interface'],
                                   'accepted_handshake_opt_in': True}}, False, False)
    for label, changed, message in (
        ('direction', source_core().replace('input logic DATA_AXI_AWREADY',
                                            'output logic DATA_AXI_AWREADY'),
         'one input port'),
        ('width', source_core().replace('input logic [3:0] DATA_AXI_BID',
                                        'input logic [2:0] DATA_AXI_BID'), 'width 4'),
        ('missing', source_core().replace('input logic DATA_AXI_WREADY,', ''),
         'one input port'),
    ):
        with pytest.raises(ValueError, match=message):
            render(tmp_path / label, True, core_override=changed)
    alias = {f'AXI_{name}': f'AXI_{name}' for name in CORE_CHANNELS}
    alias.update({f'DATA_AXI_{name}': f'DATA_AXI_{name}' for name in CORE_CHANNELS})
    alias['DATA_AXI_WREADY'] = 'AXI_WREADY'
    with pytest.raises(ValueError, match='mapped to itself|ambiguous mapping'):
        render(tmp_path / 'alias', True, mapping_override=alias)


def test_saved_dual_attempts_share_exact_generated_inputs():
    attempts = []
    for name, digest in RECEIPT_SHA.items():
        path = ROOT / f'docs/p4a-simple-sv-dual-accepted-{name}-2026-12-13.json'
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
        attempt = json.loads(path.read_text())
        assert [call['returncode'] for call in attempt['calls']] == [0, 0]
        assert 'DUAL_WRITE_READ_PROCESSOR_DONE core_aw/w/b=1/1/1 data_ar/r=1/1' in (
            attempt['calls'][1]['stdout'])
        assert 'SIMPLE_AXI_DUAL_SINK_PASS core_write=1/1 data_read=1/1 overlap=1' in (
            attempt['calls'][1]['stdout'])
        attempts.append(attempt)
    for name in ('source_pins', 'core_sha256', 'wrapper_sha256', 'bench_sha256'):
        assert attempts[0][name] == attempts[1][name], name


def test_selected_generated_dual_once(tmp_path: Path):
    for name, expected in PINS.items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, name
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    verilator = shutil.which('verilator')
    assert verilator
    core, wrapper = render(tmp_path / 'selected', True)
    bench = tmp_path / 'tb.sv'
    bench.write_text(source_bench())
    obj = tmp_path / 'obj'
    compile_argv = [verilator, '--binary', '--timing', '--Wno-fatal', '-j', '1',
                    '-DSIMULATION', '--top-module', 'tb', '--Mdir', str(obj),
                    str(bench), str(wrapper), str(core), str(ADAPTER)]
    receipt = {'source_pins': {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                               for name in PINS},
               'core_sha256': hashlib.sha256(core.read_bytes()).hexdigest(),
               'wrapper_sha256': hashlib.sha256(wrapper.read_bytes()).hexdigest(),
               'bench_sha256': hashlib.sha256(bench.read_bytes()).hexdigest(),
               'calls': []}
    for index, argv in enumerate((compile_argv, [str(obj / 'Vtb')])):
        metric = tmp_path / f'time_{index}.txt'
        run = subprocess.run(['/usr/bin/time', '-f', 'elapsed_s=%e peak_rss_kib=%M',
                              '-o', str(metric), *argv], cwd=tmp_path,
                             capture_output=True, text=True,
                             timeout=120 if index == 0 else 15)
        receipt['calls'].append({'argv': argv, 'returncode': run.returncode,
                                 'time': metric.read_text().strip(),
                                 'stdout': run.stdout[-6000:],
                                 'stderr': run.stderr[-4000:],
                                 'scratch_bytes': sum(p.stat().st_size for p in tmp_path.rglob('*')
                                                      if p.is_file())})
        (tmp_path / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
        assert run.returncode == 0, receipt
    assert 'DUAL_WRITE_READ_PROCESSOR_DONE core_aw/w/b=1/1/1 data_ar/r=1/1' in run.stdout
    assert 'SIMPLE_AXI_DUAL_SINK_PASS core_write=1/1 data_read=1/1 overlap=1' in run.stdout

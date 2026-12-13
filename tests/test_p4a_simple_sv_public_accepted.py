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
from test_p4a_axi4lite_public_sv_core_optin_read_after_write import CORE, BENCH


ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / 'internal/axi4_to_wishbone.sv'
PINS = {
    'main.py': '3fbe6817c18f9f367cbd1a935114f12ebea7e5952823074fd67962edca16c4b4',
    'core/make_wrapper.py': '522c30bad86476fcd88c756b37ee05f692249a0131653ccd2c2955c62137e2ca',
    'internal/axi4_to_wishbone.sv': '38a177241810e0a5bf231b3128834aff6315f396408e19fd1c350730c431255d',
    'tests/test_p4a_axi4lite_public_sv_core_optin_read_after_write.py':
        'f43cc0299c1d159f5da32171f21adc3df896ccad65b78252d9f19450877b9ff7',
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
    for name in sorted(CHANNELS, key=len, reverse=True):
        source = re.sub(rf'\b{name}\b', f'AXI_{name}', source)
    return source


def source_bench() -> str:
    bench = BENCH
    for name in sorted(CHANNELS, key=len, reverse=True):
        bench = re.sub(rf'\bdut\.{name}\b', f'dut.AXI_{name}', bench)
    return bench.replace('PUBLIC_SV_OPTIN_READ_AFTER_WRITE_PASS',
                         'PUBLIC_SIMPLE_AXI_ACCEPTED_PASS')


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


def test_source_selection_and_feedback_preflight(tmp_path: Path):
    for name, expected in PINS.items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, name
    omitted_core, omitted = render(tmp_path / 'omitted', None)
    _, false = render(tmp_path / 'false', False)
    true_core, selected = render(tmp_path / 'true', True)
    assert omitted.read_bytes() == false.read_bytes()
    assert '.ACCEPTED_HANDSHAKE_OPT_IN (1)' not in omitted.read_text()
    text = selected.read_text()
    assert text.count('.ACCEPTED_HANDSHAKE_OPT_IN (1)') == 1
    assert '.WB_ACK               (core_ack)                      // 1 bit' in text
    assert '.WB_ACK               (core_ack),' not in text
    instance = text.split('fixture_core Processor (', 1)[1].split(');', 1)[0]
    for name in ('AWREADY', 'WREADY', 'BID', 'BRESP', 'BVALID',
                 'ARREADY', 'RID', 'RDATA', 'RRESP', 'RVALID'):
        assert re.search(rf'\.AXI_{name}\s+\(AXI_{name}\)', instance)
    assert omitted_core.read_text() == true_core.read_text()

    base = {'files': ['core.sv'],
            'interface': {'bus_type': 'AXI', 'memory_interface': 'Single'}}
    for interface, reason in (
        ({'bus_type': 'AXI-Lite', 'memory_interface': 'Single',
          'accepted_handshake_opt_in': True}, 'requires SV or VHDL AXI Single or Dual'),
        ({'bus_type': 'AXI', 'accepted_handshake_opt_in': True},
         'complete authored interface'),
        ({'bus_type': 'AXI', 'memory_interface': 'Single',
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
    assert main._preflight_accepted_handshake_opt_in(
        {**base, 'interface': {'bus_type': 'AXI', 'memory_interface': 'Dual',
                               'accepted_handshake_opt_in': True,
                               'axi4_capability_profile': 'simple32-id4-onebeat-okay-v1'}}, False, True)
    assert main._preflight_accepted_handshake_opt_in(
        {**base, 'files': ['core.vhd'],
         'interface': {**base['interface'], 'accepted_handshake_opt_in': True,
                       'axi4_capability_profile': 'simple32-id4-onebeat-okay-v1'}},
        False, True)
    with pytest.raises(ValueError, match='requires SV or VHDL AXI Single or Dual'):
        main._preflight_accepted_handshake_opt_in(
            {**base, 'interface': {**base['interface'],
                                   'accepted_handshake_opt_in': True}}, True, True)
    with pytest.raises(ValueError, match='unselected interface'):
        main._preflight_accepted_handshake_opt_in(
            {**base, 'interface_sv': {**base['interface'],
                                     'accepted_handshake_opt_in': True},
             'interface': {**base['interface'],
                           'accepted_handshake_opt_in': True}}, False, True)
    for label, changed, message in (
        ('direction', source_core().replace('input logic AXI_AWREADY',
                                            'output logic AXI_AWREADY'), 'one input port'),
        ('width', source_core().replace('input logic [3:0] AXI_BID',
                                        'input logic [2:0] AXI_BID'), 'width 4'),
        ('missing', source_core().replace('input logic AXI_WREADY,', ''),
         'one input port'),
    ):
        with pytest.raises(ValueError, match=message):
            render(tmp_path / label, True, core_override=changed)
    alias_mapping = {f'AXI_{name}': f'AXI_{name}' for name in CHANNELS}
    alias_mapping['AXI_WREADY'] = 'AXI_AWREADY'
    with pytest.raises(ValueError, match='ambiguous mapping'):
        render(tmp_path / 'alias', True, mapping_override=alias_mapping)


def test_public_generated_simple_axi_once(tmp_path: Path):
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
    command = [verilator, '--binary', '--timing', '-j', '1', '--top-module', 'tb',
               '-DSIMULATION', '--Wno-fatal', '--Mdir', str(tmp_path / 'obj'),
               str(bench), str(core), str(wrapper), str(ADAPTER)]
    metric = tmp_path / 'compile.time'
    build = subprocess.run(['/usr/bin/time', '-f', 'elapsed_s=%e peak_rss_kib=%M',
                            '-o', str(metric), *command], cwd=tmp_path,
                           capture_output=True, text=True, timeout=120)
    receipt = {'argv': command, 'compile_returncode': build.returncode,
               'compile_time': metric.read_text().strip() if metric.exists() else '',
               'compile_stderr': build.stderr[-4000:],
               'source_sha256': {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                                 for name in ('main.py', 'core/make_wrapper.py',
                                              'internal/axi4_to_wishbone.sv')},
               'core_sha256': hashlib.sha256(core.read_bytes()).hexdigest(),
               'wrapper_sha256': hashlib.sha256(wrapper.read_bytes()).hexdigest()}
    (tmp_path / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    assert build.returncode == 0, receipt
    run_argv = [str(tmp_path / 'obj' / 'Vtb')]
    run = subprocess.run(run_argv, cwd=tmp_path, capture_output=True,
                         text=True, timeout=15)
    receipt.update(run_argv=run_argv, run_returncode=run.returncode,
                   run_stdout=run.stdout, run_stderr=run.stderr,
                   scratch_bytes=sum(p.stat().st_size for p in tmp_path.rglob('*') if p.is_file()))
    (tmp_path / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    assert run.returncode == 0, receipt
    assert 'PUBLIC_SIMPLE_AXI_ACCEPTED_PASS' in run.stdout

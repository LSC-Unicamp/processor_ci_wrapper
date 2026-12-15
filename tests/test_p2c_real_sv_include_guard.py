"""Bounded in-tree include guard check; real Verilator case is opt-in.

P2C_REAL_SV_INCLUDE=1 runs one public generation with real Verilator -E and
model-free staged validation. Rendering is deliberately fixed to the accepted
known-good synthetic wrapper so this test isolates source-copy promotion.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import main  # noqa: E402
from core import hdl_process  # noqa: E402
from core import source_tree_integrity as tree  # noqa: E402


KNOWN_GOOD = ROOT / 'tests/fixtures/known_good/processorci_top.sv'
KNOWN_GOOD_SHA = '93ca9c121aa704727caa7d74fd4d17a59f424162f76efa31c37afa53f75d7a13'
TOP = (b'`include "shared.vh"\n'
       b'module chip #(parameter int WIDTH = `WIDTH, '
       b'parameter logic [31:0] MAGIC = `MARK) '
       b'(output logic [WIDTH-1:0] marker);\n'
       b'  assign marker = MAGIC;\nendmodule\n')
SELECTED = b'`include "nested/deep.vh"\n'
NESTED = b'`define WIDTH 32\n`define MARK 32\'h00000005\n'
ALTERNATE = b'`define WIDTH 8\n`define MARK 8\'hde\n'

REGEN_TOP = b'''`timescale 1ns / 1ps
`include "shared.vh"
module chip (
    input logic clk_i, rst_i, ack_i,
    input logic [31:0] rdata_i,
    output logic cyc_o, stb_o, we_o,
    output logic [3:0] sel_o,
    output logic [31:0] addr_o, wdata_o
);
    logic [1:0] state;
    always_ff @(posedge clk_i or posedge rst_i) begin
        if (rst_i) state <= 0;
        else if (state == 0) state <= 1;
        else if (state == 1 && ack_i) state <= 2;
    end
    assign cyc_o = state == 1;
    assign stb_o = cyc_o;
    assign we_o = cyc_o;
    assign sel_o = 4'hf;
    assign addr_o = 32'h3c;
    assign wdata_o = `MARK;
endmodule
'''
REGEN_INSTANCE = '''chip Processor (
    .clk_i(clk_core), .rst_i(rst_core),
    .ack_i(core_ack), .rdata_i(core_data_in),
    .cyc_o(core_cyc), .stb_o(core_stb), .we_o(core_we),
    .sel_o(core_sel), .addr_o(core_addr), .wdata_o(core_data_out)
);'''
REGEN_WRAPPER_SHA = '6f1c236beea8bef082c9f671b4c72ad2f8f236358f0a3f5d5beba2d6dd54e7cc'


def regeneration_fixture(root: Path):
    config, source, output = (root / name for name in ('config', 'source', 'output'))
    config.mkdir(); source.mkdir(); output.mkdir()
    (source / 'selected/nested').mkdir(parents=True)
    (source / 'other').mkdir()
    (source / 'top.sv').write_bytes(REGEN_TOP)
    (source / 'selected/shared.vh').write_bytes(SELECTED)
    (source / 'selected/nested/deep.vh').write_bytes(NESTED)
    (source / 'other/shared.vh').write_bytes(ALTERNATE)
    (config / 'chip.json').write_text(json.dumps({
        'top_module': 'chip', 'files': ['top.sv'],
        'include_dirs': ['selected'],
        'interface': {'bus_type': 'Wishbone', 'memory_interface': 'Single'},
        'connections': {},
    }))
    destination = output / 'chip.sv'
    destination.write_bytes(b'known-good prior\n')
    return config, source, output, destination


@pytest.mark.skipif(os.environ.get('P2C_REAL_SV_REGEN') != '1',
                    reason='opt-in pinned model-free regeneration and validation')
def test_real_private_regeneration_matches_pinned_wrapper_and_validates(tmp_path):
    mem_kib = next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()
                   if line.startswith('MemAvailable:'))
    assert mem_kib >= 12 * 1024 * 1024
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    assert subprocess.check_output(['verilator', '--version'], text=True).strip() == (
        'Verilator 5.054 2026-11-01 rev v5.054')
    config, source, output, destination = regeneration_fixture(tmp_path)
    initial = destination.read_bytes()
    source_pins = tree.snapshot_source_tree(source)
    config_pin = hashlib.sha256((config / 'chip.json').read_bytes()).hexdigest()
    build = tmp_path / 'build'
    build.mkdir()
    captures = {'preprocess_argv': [], 'validator_calls': [], 'validator': None,
                'source_pins': source_pins, 'config_sha256': config_pin,
                'expected_wrapper_sha256': REGEN_WRAPPER_SHA}
    original_process = hdl_process.subprocess.run
    original_capture = hdl_process._run_capture
    original_validate = hdl_process.validate_wrapper_simulation

    def command(argv, *args, **kwargs):
        if argv and Path(str(argv[0])).name == 'verilator' and '-E' in argv:
            captures['preprocess_argv'].append(list(map(str, argv)))
        return original_process(argv, *args, **kwargs)

    def capture(argv, cwd, **kwargs):
        result = original_capture(argv, cwd, **kwargs)
        captures['validator_calls'].append({
            'argv': list(map(str, argv)), 'cwd': str(cwd),
            'returncode': result.returncode,
        })
        return result

    def validate(**kwargs):
        kwargs['timeout'] = 120
        result = original_validate(**kwargs)
        captures['validator'] = {key: result[key] for key in
                                 ('status', 'stage', 'signature_found', 'smoke_only', 'reason')}
        return result

    with mock.patch.object(main, 'BUILD_DIR', str(build)), \
         mock.patch.object(hdl_process, 'BUILD_DIR', str(build)), \
         mock.patch.object(main, 'generate_instance', return_value=(REGEN_INSTANCE, '', '')), \
         mock.patch.object(hdl_process.subprocess, 'run', side_effect=command), \
         mock.patch.object(hdl_process, '_run_capture', side_effect=capture), \
         mock.patch.object(hdl_process, 'validate_wrapper_simulation', side_effect=validate):
        main.build_wrapper(str(config), 'chip', 0, 'unused', str(source),
                           str(output), False, False,
                           source_tree_integrity=True,
                           expected_wrapper_sha256=REGEN_WRAPPER_SHA)
    captures['actual_wrapper_sha256'] = hashlib.sha256(destination.read_bytes()).hexdigest()
    captures['scratch_bytes'] = sum(path.stat().st_size for path in tmp_path.rglob('*')
                                    if path.is_file())
    captures['source_pins_unchanged'] = tree.snapshot_source_tree(source) == source_pins
    captures['config_pin_unchanged'] = (
        hashlib.sha256((config / 'chip.json').read_bytes()).hexdigest() == config_pin)
    captures['prior_was_distinct'] = initial != destination.read_bytes()
    assert captures['actual_wrapper_sha256'] == REGEN_WRAPPER_SHA
    assert captures['source_pins_unchanged'] and captures['config_pin_unchanged']
    assert captures['prior_was_distinct']
    assert captures['validator']['status'] == 'pass'
    assert captures['validator']['signature_found'] is True
    assert len(captures['preprocess_argv']) == 1
    assert [call['returncode'] for call in captures['validator_calls']] == [0, 0]
    report = os.environ.get('P2C_REAL_SV_REGEN_REPORT')
    if report:
        Path(report).write_text(json.dumps(captures, indent=2) + '\n')


def fixture(root: Path):
    config, source, output = (root / name for name in ('config', 'source', 'output'))
    config.mkdir(); source.mkdir(); output.mkdir()
    (source / 'selected/nested').mkdir(parents=True)
    (source / 'other').mkdir()
    (source / 'top.sv').write_bytes(TOP)
    (source / 'selected/shared.vh').write_bytes(SELECTED)
    (source / 'selected/nested/deep.vh').write_bytes(NESTED)
    (source / 'other/shared.vh').write_bytes(ALTERNATE)
    (config / 'chip.json').write_text(json.dumps({
        'top_module': 'chip', 'files': ['top.sv'],
        'include_dirs': ['selected'],
        'interface': {'bus_type': 'Wishbone', 'memory_interface': 'Single'},
        'connections': {},
    }))
    prior = KNOWN_GOOD.read_bytes() + b'\n// distinct valid prior wrapper\n'
    destination = output / 'chip.sv'
    destination.write_bytes(prior)
    return config, source, output, destination, prior


def test_private_tree_copies_nested_bytes_and_keeps_duplicate_distinct(tmp_path):
    _, source, _, _, _ = fixture(tmp_path)
    snapshot = tree.snapshot_source_tree(source)
    private = tmp_path / 'private'
    tree.copy_verified_source_tree(source, private, snapshot, ('selected',))
    assert (private / 'selected/nested/deep.vh').read_bytes() == NESTED
    assert (private / 'other/shared.vh').read_bytes() == ALTERNATE
    assert snapshot == tree.snapshot_source_tree(private)
    assert hashlib.sha256(KNOWN_GOOD.read_bytes()).hexdigest() == KNOWN_GOOD_SHA


@pytest.mark.parametrize('name', ('/tmp/external.vh', '../external.vh'))
def test_external_or_escaping_include_rejects_before_preprocessing(tmp_path, name):
    config, source, output, destination, prior = fixture(tmp_path)
    (source / 'top.sv').write_text(f'`include "{name}"\nmodule chip; endmodule\n')
    with mock.patch.object(main, 'process_verilog') as process:
        with pytest.raises(RuntimeError, match='Source-tree integrity rejects include path'):
            main.build_wrapper(str(config), 'chip', 0, 'unused', str(source),
                               str(output), False, False, source_tree_integrity=True)
        process.assert_not_called()
    assert destination.read_bytes() == prior


@pytest.mark.skipif(os.environ.get('P2C_REAL_SV_INCLUDE') != '1',
                    reason='opt-in real Verilator preprocessing and validation')
def test_real_private_preprocess_and_validation_reject_original_mutation(tmp_path):
    mem_kib = next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()
                   if line.startswith('MemAvailable:'))
    assert mem_kib >= 12 * 1024 * 1024
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    assert subprocess.check_output(['verilator', '--version'], text=True).strip() == (
        'Verilator 5.054 2026-11-01 rev v5.054')
    config, source, output, destination, prior = fixture(tmp_path)
    build = tmp_path / 'build'
    build.mkdir()
    original_process = main.process_verilog
    original_simulate = main.simulate_to_check
    original_validate = hdl_process.validate_wrapper_simulation
    captures = {'commands': [], 'validator': [], 'private_source': None}

    def process(*args, **kwargs):
        private = Path(args[5])
        assert private != source
        assert (private / 'selected/nested/deep.vh').read_bytes() == NESTED
        assert (private / 'other/shared.vh').read_bytes() == ALTERNATE
        captures['private_source'] = str(private)
        result = original_process(*args, **kwargs)
        header = result[0]
        assert '32\'h00000005' in header and '8\'hde' not in header
        return result

    def render(processor, _instance, _bus, _dual, target, _assign, _signals, **_kwargs):
        (Path(target) / f'{processor}.sv').write_bytes(KNOWN_GOOD.read_bytes())

    def validate(**kwargs):
        kwargs['timeout'] = 120
        result = original_validate(**kwargs)
        captures['validator'].append({key: result[key] for key in
                                      ('status', 'stage', 'signature_found', 'smoke_only', 'reason')})
        return result

    original_capture = hdl_process._run_capture
    def command(argv, cwd, **kwargs):
        result = original_capture(argv, cwd, **kwargs)
        captures['commands'].append({'argv': list(map(str, argv)),
                                     'cwd': str(cwd), 'returncode': result.returncode})
        return result

    def simulate(processor, files, flags, target, **kwargs):
        private = Path(captures['private_source'])
        assert str(private / 'top.sv') in files
        assert f'-I{private / "selected"}' in flags
        (source / 'selected/nested/deep.vh').write_bytes(
            b'`define WIDTH 32\n`define MARK 32\'h00000006\n')
        assert (private / 'selected/nested/deep.vh').read_bytes() == NESTED
        return original_simulate(processor, files, flags, target, **kwargs)

    with mock.patch.object(main, 'BUILD_DIR', str(build)), \
         mock.patch.object(hdl_process, 'BUILD_DIR', str(build)), \
         mock.patch.object(main, 'process_verilog', side_effect=process), \
         mock.patch.object(main, 'generate_instance', return_value=('chip u_chip();', '', '')), \
         mock.patch.object(main, 'generate_wrapper', side_effect=render), \
         mock.patch.object(main, 'simulate_to_check', side_effect=simulate), \
         mock.patch.object(hdl_process, 'validate_wrapper_simulation', side_effect=validate), \
         mock.patch.object(hdl_process, '_run_capture', side_effect=command):
        with pytest.raises(RuntimeError, match='Source-tree integrity changed before promotion'):
            main.build_wrapper(str(config), 'chip', 0, 'unused', str(source),
                               str(output), False, False, source_tree_integrity=True)
    assert destination.read_bytes() == prior
    assert len(captures['validator']) == 1
    assert captures['validator'][0]['status'] == 'pass'
    assert captures['validator'][0]['signature_found'] is True
    assert [call['returncode'] for call in captures['commands']] == [0, 0]
    assert not Path(captures['private_source']).exists()
    report = os.environ.get('P2C_REAL_SV_INCLUDE_REPORT')
    if report:
        Path(report).write_text(json.dumps(captures, indent=2) + '\n')

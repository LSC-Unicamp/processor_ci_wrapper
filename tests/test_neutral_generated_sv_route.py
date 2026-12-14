"""Selected generated SV route consumes neutral sources and validation policy."""

import json
import subprocess
import tempfile
from pathlib import Path
from unittest import mock

import pytest

import main


ROOT = Path(__file__).resolve().parents[1]
SOURCE = '''module chip(input logic clk_i, input logic rst_i,
    output logic cyc_o, stb_o, we_o,
    output logic [3:0] sel_o,
    output logic [31:0] addr_o, wdata_o,
    input logic ack_i, input logic [31:0] rdata_i);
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
  assign wdata_o = 32'h5;
endmodule
'''
CONNECTIONS = {
    'clk_core': 'clk_i', 'rst_core': 'rst_i', 'core_cyc': 'cyc_o',
    'core_stb': 'stb_o', 'core_we': 'we_o', 'core_sel': 'sel_o',
    'core_addr': 'addr_o', 'core_data_out': 'wdata_o',
    'core_ack': 'ack_i', 'core_data_in': 'rdata_i',
}


def _fixture(root: Path):
    source = root / 'source'
    source.mkdir()
    (source / 'chip.sv').write_text(SOURCE)
    subprocess.run(['git', 'init', '-q', str(source)], check=True)
    subprocess.run(['git', '-C', str(source), 'add', '.'], check=True)
    subprocess.run(['git', '-C', str(source), '-c', 'user.name=Fixture',
                    '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'pin'], check=True)
    revision = subprocess.check_output(['git', '-C', str(source), 'rev-parse', 'HEAD'],
                                       text=True).strip()
    config = root / 'config'
    config.mkdir()
    flat = {'files': ['chip.sv'], 'top_module': 'chip', 'include_dirs': [],
            'extra_flags': [], 'simulation_extra_flags': [],
            'interface': {'bus_type': 'Wishbone', 'memory_interface': 'Single'},
            'connections': CONNECTIONS}
    (config / 'chip.json').write_text(json.dumps(flat))
    neutral_dir = root / 'neutral'
    neutral_dir.mkdir()
    neutral = neutral_dir / 'chip.json'
    neutral.write_text(json.dumps({
        'kind': 'core-config', 'schema_version': '1.1.0', 'config_key': 'chip',
        'name': 'Chip', 'folder': 'source', 'repository': 'fixture',
        'source_revision': revision,
        'source_sets': {'files': ['chip.sv'], 'include_dirs': []},
        'elaboration': {'top': 'chip'},
        'execution': {'validation': {
            'reason': 'Selected generated Wrapper job', 'evidence_ref': 'fixture',
            'review_target': 'WRAP-02', 'backend': 'verilator',
            'timeout_seconds': 29, 'simulation_cycles': 37,
            'program_image': {'root': 'wrapper', 'path': 'internal/memory.hex'},
            'second_memory': False,
        }},
    }))
    return source, config, neutral, flat


def _build(root: Path, source: Path, config: Path, neutral: Path | None):
    output = root / ('neutral-output' if neutral else 'legacy-output')
    return main.build_wrapper(
        config=str(config), processor='chip', context=10, model='unused',
        processor_path=str(source), output=str(output), convert=False, format=False,
        neutral_generation=neutral is not None,
        neutral_core_config=str(neutral) if neutral else None,
    ), output


def test_neutral_generation_keeps_rendered_bytes_and_uses_job_policy():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        source, config, neutral, _ = _fixture(root)
        document = json.loads(neutral.read_text())
        document['source_sets']['stages'] = {'wrapper_validation': {}}
        document['execution']['wrapper_validation'] = (
            document['execution']['validation'] | {'timeout_seconds': 41})
        neutral.write_text(json.dumps(document))
        with mock.patch.object(main, 'process_verilog',
                               return_value=(SOURCE, [], [], [str(source / 'chip.sv')])), \
             mock.patch.object(main, 'simulate_to_check') as legacy:
            _, old_output = _build(root, source, config, None)
        legacy.assert_called_once()
        with mock.patch.object(main, 'process_verilog',
                               return_value=(SOURCE, [], [], [str(source / 'chip.sv')])) as prepare, \
             mock.patch.object(main, 'validate_wrapper_simulation',
                               return_value={'status': 'pass', 'stage': 'runtime'}) as validation:
            receipt, new_output = _build(root, source, config, neutral)
        assert prepare.call_args.kwargs['get_files_in_project'] is False
        assert (old_output / 'chip.sv').read_bytes() == (new_output / 'chip.sv').read_bytes()
        assert receipt['schema'] == 'wrapper-neutral-generation/v1'
        assert receipt['stage'] == 'wrapper_validation'
        assert receipt['promoted_wrapper']['path'] == str(new_output / 'chip.sv')
        assert receipt['validation']['status'] == 'pass'
        call = validation.call_args.kwargs
        assert call['timeout'] == 41 and call['simulation_cycles'] == 37
        assert call['memory_file'] == str(ROOT / 'internal/memory.hex')
        assert call['files_list'] == [str(source / 'chip.sv')]
        assert call['build_dir'].parent != old_output


def test_neutral_generation_rejects_drift_before_staging():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        source, config, neutral, flat = _fixture(root)
        (root / 'neutral-output').mkdir()
        known_good = root / 'neutral-output/chip.sv'
        known_good.write_bytes(b'known-good')
        for change in ({'top_module': 'other'}, {'extra_flags': ['--latches']},
                       {'files': ['wrong.sv']}):
            (config / 'chip.json').write_text(json.dumps(flat | change))
            with mock.patch.object(main, 'process_verilog') as process:
                with pytest.raises(ValueError, match='neutral generation'):
                    _build(root, source, config, neutral)
            process.assert_not_called()
            assert known_good.read_bytes() == b'known-good'


def test_neutral_generation_rejects_changed_candidate_before_promotion():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        source, config, neutral, _ = _fixture(root)
        (root / 'neutral-output').mkdir()
        known_good = root / 'neutral-output/chip.sv'
        known_good.write_bytes(b'known-good')

        def change_candidate(**kwargs):
            Path(kwargs['wrapper_path']).write_bytes(b'changed')
            return {'status': 'pass', 'stage': 'runtime'}

        with mock.patch.object(main, 'process_verilog',
                               return_value=(SOURCE, [], [], [str(source / 'chip.sv')])), \
             mock.patch.object(main, 'validate_wrapper_simulation', side_effect=change_candidate):
            with pytest.raises(RuntimeError, match='candidate or include tree changed'):
                _build(root, source, config, neutral)
        assert known_good.read_bytes() == b'known-good'

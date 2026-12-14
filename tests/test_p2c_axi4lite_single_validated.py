"""Focused staged validation of the exact selected AXI4-Lite Single fixture."""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

import main
from core.axi4lite_single_staged_validation import validate_staged_axi4lite_single


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'core/fixtures/axi4lite_single_core.sv'
VHDL_SOURCE = ROOT / 'core/fixtures/axi4lite_single_core.vhd'
EXPECTED = '7b8afa4492c5d8009864ef557e079b3a78b57baa1e3f1133e621fa4b6c0fec7c'
VHDL_EXPECTED = '68490bd1f3ad7b4a547b5799a88a18ddd5b354d3b444a165359cf409f611d193'
CHANNELS = (
    'AWADDR', 'AWPROT', 'AWVALID', 'AWREADY', 'WDATA', 'WSTRB',
    'WVALID', 'WREADY', 'BRESP', 'BVALID', 'BREADY', 'ARADDR',
    'ARPROT', 'ARVALID', 'ARREADY', 'RDATA', 'RRESP', 'RVALID',
    'RREADY',
)


def _candidate(root: Path) -> tuple[Path, Path]:
    source, config, output = (root / name for name in ('source', 'config', 'output'))
    source.mkdir(parents=True)
    config.mkdir()
    selected = source / 'fixture_core.sv'
    selected.write_bytes(SOURCE.read_bytes())
    (config / 'fixture.json').write_text(json.dumps({
        'files': [selected.name], 'top_module': 'fixture_core',
        'interface': {
            'bus_type': 'AXI-Lite', 'memory_interface': 'Single',
            'decoupled_write_opt_in': True,
            'axi4lite_capability_profile': 'lite32-serial-okay-cancel-v1',
        },
        'connections': {name: name for name in CHANNELS},
    }))
    with mock.patch('core.axi4lite_selected_observation.observe_selected_axi4lite_single',
                    return_value=SimpleNamespace(status='admitted')), \
         mock.patch.object(main, 'process_verilog',
                           return_value=(selected.read_text(), [], [], [str(selected)])), \
         mock.patch.object(main, 'simulate_to_check'):
        main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                           str(output), False, False,
                           require_selected_p2b_binding=True)
    candidate = output / 'fixture.sv'
    assert hashlib.sha256(candidate.read_bytes()).hexdigest() == EXPECTED
    return candidate, selected


def _vhdl_candidate(root: Path) -> tuple[Path, Path]:
    source, config, output = (root / name for name in ('source', 'config', 'output'))
    source.mkdir(parents=True)
    config.mkdir()
    selected = source / 'fixture_core.vhd'
    selected.write_bytes(VHDL_SOURCE.read_bytes())
    (config / 'fixture.json').write_text(json.dumps({
        'files': [selected.name], 'top_module': 'fixture_core',
        'interface': {
            'bus_type': 'AXI-Lite', 'memory_interface': 'Single',
            'decoupled_write_opt_in': True,
            'axi4lite_capability_profile': 'lite32-serial-okay-cancel-v1',
        },
        'connections': {name: name for name in CHANNELS},
    }))
    with mock.patch('core.axi4lite_selected_observation.observe_selected_axi4lite_single',
                    return_value=SimpleNamespace(status='admitted')), \
         mock.patch.object(main, 'process_vhdl',
                           return_value=(selected.read_text(), [], [], [str(selected)])), \
         mock.patch.object(main, 'simulate_to_check'):
        main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                           str(output), False, False,
                           require_selected_p2b_binding=True)
    candidate = output / 'fixture.vhd'
    assert hashlib.sha256(candidate.read_bytes()).hexdigest() == VHDL_EXPECTED
    return candidate, selected


def test_selected_staged_candidate_executes_write_then_read(tmp_path):
    candidate, source = _candidate(tmp_path)
    report = validate_staged_axi4lite_single(
        candidate, tmp_path / 'validation', is_vhdl=False, source_files=(source,))
    assert report['status'] == 'pass'
    assert 'PUBLIC_SV_OPTIN_READ_AFTER_WRITE_PASS' in report['result']
    assert report['machine_backing']['readback_word'] == '112233d4'
    assert report['machine_backing']['verified_harness_backing'] == 'single_shared'


def test_wrong_candidate_and_language_type_refuse_before_build(tmp_path):
    candidate, source = _candidate(tmp_path)
    known_good = tmp_path / 'known_good.sv'
    known_good.write_bytes(b'known-good')
    candidate.write_bytes(candidate.read_bytes() + b'\n')
    with pytest.raises(RuntimeError, match='input drift'):
        validate_staged_axi4lite_single(candidate, tmp_path / 'reject',
                                        is_vhdl=False, source_files=(source,))
    with pytest.raises(ValueError, match='language must be Boolean'):
        validate_staged_axi4lite_single(candidate, tmp_path / 'reject_vhdl',
                                        is_vhdl='yes', source_files=(source,))
    assert known_good.read_bytes() == b'known-good'
    assert not (tmp_path / 'reject').exists()
    assert not (tmp_path / 'reject_vhdl').exists()


def test_selected_vhdl_staged_candidate_executes_write_then_read(tmp_path):
    candidate, source = _vhdl_candidate(tmp_path)
    report = validate_staged_axi4lite_single(
        candidate, tmp_path / 'validation', is_vhdl=True, source_files=(source,))
    assert report['status'] == 'pass'
    assert report['result'] == 'GENERATED_VHDL_ACTIVE_PASS requests=2 acks=2'
    assert report['machine_backing']['readback_word'] == '12343344'
    assert report['machine_backing']['verified_harness_backing'] == 'single_shared'


def test_vhdl_candidate_drift_refuses_before_build(tmp_path):
    candidate, source = _vhdl_candidate(tmp_path)
    candidate.write_bytes(candidate.read_bytes() + b'\n')
    with pytest.raises(RuntimeError, match='input drift'):
        validate_staged_axi4lite_single(candidate, tmp_path / 'reject',
                                        is_vhdl=True, source_files=(source,))
    assert not (tmp_path / 'reject').exists()

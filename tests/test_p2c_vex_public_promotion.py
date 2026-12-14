"""Public Vex candidate promotion and known-good preservation, without HDL."""

import hashlib
import json
from pathlib import Path
import shutil
from unittest import mock

import pytest

import main
from core import vexriscv_dual_admission as pin


SELECTION = main.VexRiscvDualSimulationSelection(
    'SIMULATION', 'error-free-sink-v1',
    'core_sink_quiesced_i', 'data_mem_sink_quiesced_i',
)
ENDPOINT = Path(main.__file__).resolve().parent / 'internal/vexriscv_wb_word30_endpoint.sv'


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _pins() -> dict[str, str]:
    return {name: _sha(path) for name, path in (
        ('config', pin._CONFIG), ('selected_rtl', pin._SOURCE),
        ('verilator', pin._TOOL), ('endpoint', ENDPOINT),
    )}


def _invoke(output: Path, *, validate: bool = False) -> None:
    # The selected public route must bypass model, SBT and HDL execution.
    with mock.patch.object(main, 'process_verilog', side_effect=AssertionError('preprocess')), \
         mock.patch.object(main, 'extract_interface_and_memory_ports',
                           side_effect=AssertionError('model')), \
         mock.patch.object(main, 'run_isolated_script', side_effect=AssertionError('SBT')), \
         mock.patch.object(main, 'validate_wrapper_simulation',
                           side_effect=AssertionError('HDL validation')):
        main.build_wrapper(
            str(pin._CONFIG.parent), 'VexRiscv', 10, 'unused',
            str(pin._CHECKOUT), str(output), False, False,
            vexriscv_dual_simulation=SELECTION,
            vexriscv_dual_validate=validate,
        )


def test_two_public_vex_jobs_reproduce_current_pins_and_candidate(tmp_path):
    before = _pins()
    assert before['config'] == pin._CONFIG_SHA256
    assert before['selected_rtl'] == pin._SOURCE_SHA256
    assert before['verilator'] == pin._TOOL_SHA256
    outputs = (tmp_path / 'job1' / 'output', tmp_path / 'job2' / 'output')
    digests = []
    for output in outputs:
        output.mkdir(parents=True)
        known = output / 'VexRiscv.sv'
        known.write_bytes(b'known-good-wrapper\n')
        _invoke(output)
        assert known.read_bytes() != b'known-good-wrapper\n'
        assert tuple(path.name for path in output.iterdir()) == ('VexRiscv.sv',)
        assert not list(output.parent.glob('.wrapper-vex-simulation-*'))
        digests.append(_sha(known))
        assert _pins() == before
    assert digests[0] == digests[1]
    assert (outputs[0] / 'VexRiscv.sv').read_bytes() == (
        outputs[1] / 'VexRiscv.sv').read_bytes()
    print(f'VEX_PUBLIC_P2C_CANDIDATE_SHA256={digests[0]}')


@pytest.mark.parametrize('mutation', ('candidate', 'source_read'))
def test_public_vex_pre_promotion_drift_preserves_known_good(tmp_path, mutation):
    before = _pins()
    output = tmp_path / 'output'
    output.mkdir()
    known = output / 'VexRiscv.sv'
    known.write_bytes(b'known-good-wrapper\n')
    original_digest = main._regular_candidate_digest
    original_read = pin._read_regular
    armed = False
    mutation_seen = False

    def digest(candidate: Path) -> str:
        nonlocal armed, mutation_seen
        value = original_digest(candidate)
        if not armed:
            armed = True
            if mutation == 'candidate':
                candidate.write_bytes(candidate.read_bytes() + b'// drift\n')
                mutation_seen = True
        return value

    def source_read(path: Path) -> bytes:
        nonlocal mutation_seen
        value = original_read(path)
        if armed and mutation == 'source_read' and Path(path) == pin._SOURCE:
            mutation_seen = True
            return value + b'\n'
        return value

    with mock.patch.object(main, '_regular_candidate_digest', side_effect=digest), \
         mock.patch.object(pin, '_read_regular', side_effect=source_read):
        with pytest.raises((ValueError, RuntimeError)):
            _invoke(output)
    assert mutation_seen
    assert known.read_bytes() == b'known-good-wrapper\n'
    assert tuple(path.name for path in output.iterdir()) == ('VexRiscv.sv',)
    assert not list(output.parent.glob('.wrapper-vex-simulation-*'))
    assert _pins() == before


def test_public_vex_staged_verdict_failure_preserves_known_good(tmp_path):
    from core import vexriscv_dual_staged_validation as staged

    output = tmp_path / 'output'
    output.mkdir()
    known = output / 'VexRiscv.sv'
    known.write_bytes(b'known-good-wrapper\n')
    with mock.patch.object(staged, 'validate_staged_vexriscv_dual',
                           side_effect=RuntimeError('bounded run failed')) as validator:
        with pytest.raises(RuntimeError, match='bounded run failed'):
            _invoke(output, validate=True)
    assert validator.call_count == 1
    assert known.read_bytes() == b'known-good-wrapper\n'
    assert tuple(path.name for path in output.iterdir()) == ('VexRiscv.sv',)
    assert not list(output.parent.glob('.wrapper-vex-simulation-*'))


def test_two_validated_public_vex_jobs_reproduce_candidate_and_verdict(tmp_path):
    from core import vexriscv_dual_staged_validation as staged

    original = staged.validate_staged_vexriscv_dual
    reports = []

    def capture(candidate, build_root):
        report = original(candidate, build_root)
        saved = tmp_path / f'job{len(reports) + 1}-logs'
        shutil.copytree(build_root, saved, ignore=shutil.ignore_patterns('obj'))
        reports.append(report)
        return report

    before = _pins()
    digests = []
    with mock.patch.object(staged, 'validate_staged_vexriscv_dual', side_effect=capture):
        for number in (1, 2):
            output = tmp_path / f'job{number}' / 'output'
            output.mkdir(parents=True)
            known = output / 'VexRiscv.sv'
            known.write_bytes(b'known-good-wrapper\n')
            _invoke(output, validate=True)
            digests.append(_sha(known))
            assert tuple(path.name for path in output.iterdir()) == ('VexRiscv.sv',)
            assert not list(output.parent.glob('.wrapper-vex-simulation-*'))
    assert _pins() == before
    assert len(reports) == 2
    assert digests[0] == digests[1] == staged._CANDIDATE_SHA256
    assert reports[0]['result'] == reports[1]['result']
    assert reports[0]['status'] == reports[1]['status'] == 'pass'
    (tmp_path / 'validated-results.json').write_text(
        json.dumps({'candidate_sha256': digests, 'reports': reports}, indent=2) + '\n')

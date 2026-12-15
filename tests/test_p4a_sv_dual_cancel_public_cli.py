"""Finite public --validate selection of the pinned SV dual cancellation sink."""

import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

import main
from test_p4a_sv_dual_cancel_validator import generated_wrapper


ROOT = Path(__file__).resolve().parents[1]


def _cli(tmp_path: Path, *options: str) -> list[str]:
    core, wrapper = generated_wrapper(tmp_path)
    return [sys.executable, str(ROOT / 'main.py'), '--validate', '-p', 'fixture',
            '--wrapper-path', str(wrapper), '--rtl-file', str(core), *options]


def test_public_selection_and_rejections(tmp_path: Path, monkeypatch, capsys):
    selected = _cli(tmp_path / 'selected', '--second-memory',
                    '--sv-dual-bundled-sink-contract',
                    '--extra-flag=-DWRAPPER_MEMORY_ACK_DELAY_CYCLES=3')
    with mock.patch.object(main, 'validate_wrapper_simulation', return_value={
            'status': 'pass'}) as validator:
        monkeypatch.setattr(sys, 'argv', selected[1:])
        with pytest.raises(SystemExit) as exit_info:
            main.main()
    assert exit_info.value.code == 0
    assert json.loads(capsys.readouterr().out)['status'] == 'pass'
    kwargs = validator.call_args.kwargs
    assert kwargs['sv_dual_bundled_sink_contract'] is True
    assert kwargs['second_memory'] is True
    assert kwargs['extra_flags'] == ['-DWRAPPER_MEMORY_ACK_DELAY_CYCLES=3']

    plain = _cli(tmp_path / 'plain', '--second-memory')
    with mock.patch.object(main, 'validate_wrapper_simulation', return_value={
            'status': 'pass'}) as validator:
        monkeypatch.setattr(sys, 'argv', plain[1:])
        with pytest.raises(SystemExit) as exit_info:
            main.main()
    assert exit_info.value.code == 0
    assert 'sv_dual_bundled_sink_contract' not in validator.call_args.kwargs
    capsys.readouterr()

    for args, reason in (
        (['--sv-dual-bundled-sink-contract'], 'requires an SV Dual wrapper'),
        (['--second-memory', '--sv-dual-bundled-sink-contract',
          '--include-dir', '/tmp'], 'does not accept --include-dir'),
        (['--second-memory', '--sv-dual-bundled-sink-contract',
          '--extra-flag=-DMANUAL=1'], 'accepts only a positive Memory ACK delay'),
    ):
        invalid = _cli(tmp_path / f'invalid_{len(args)}_{len(reason)}', *args)
        with mock.patch.object(main, 'validate_wrapper_simulation') as validator:
            monkeypatch.setattr(sys, 'argv', invalid[1:])
            with pytest.raises(SystemExit) as exit_info:
                main.main()
        assert exit_info.value.code == 2
        assert reason in capsys.readouterr().err
        validator.assert_not_called()

    with mock.patch.object(main, 'build_wrapper') as generator:
        monkeypatch.setattr(sys, 'argv', ['main.py', '-p', 'fixture',
                                        '--sv-dual-bundled-sink-contract'])
        with pytest.raises(SystemExit) as exit_info:
            main.main()
    assert exit_info.value.code == 2
    assert 'applies only to --validate' in capsys.readouterr().err
    generator.assert_not_called()


def test_public_selected_generated_validator_once(tmp_path: Path):
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    assert shutil.which('verilator')
    argv = _cli(tmp_path / 'live', '--second-memory',
                '--sv-dual-bundled-sink-contract',
                '--extra-flag=-DWRAPPER_MEMORY_ACK_DELAY_CYCLES=3',
                '--simulation-cycles', '120', '--timeout', '90')
    core = tmp_path / 'live' / 'source' / 'core.sv'
    wrapper = tmp_path / 'live' / 'output' / 'fixture.sv'
    metric = tmp_path / 'time.txt'
    result = subprocess.run(
        ['/usr/bin/time', '-f', 'elapsed_s=%e peak_rss_kib=%M', '-o', str(metric), *argv],
        cwd=ROOT, capture_output=True, text=True, timeout=120, check=False)
    receipt = {
        'argv': argv,
        'returncode': result.returncode,
        'time': metric.read_text().strip() if metric.exists() else '',
        'stdout': result.stdout,
        'stderr_tail': result.stderr[-4000:],
        'core_sha256': hashlib.sha256(core.read_bytes()).hexdigest(),
        'wrapper_sha256': hashlib.sha256(wrapper.read_bytes()).hexdigest(),
        'source_sha256': {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                          for name in ('main.py', 'core/hdl_process.py',
                                       'internal/axi4lite_to_wishbone.sv',
                                       'internal/memory.sv', 'internal/verification_top.sv')},
    }
    (tmp_path / 'public_receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    assert result.returncode == 0, receipt
    lines = result.stdout.splitlines()
    assert len(lines) == 1, lines
    outcome = json.loads(lines[0])
    assert outcome['status'] == 'pass', outcome
    assert outcome['signature_found'] is True and outcome['smoke_only'] is True

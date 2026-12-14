"""Opt-in two-job staged repeat for the pinned real PicoRV32 direct route."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from unittest import mock

import pytest

import main
from core.contract_json import contract_to_json
from test_p2b_public_typed_sv_direct import _pico_inputs


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _normalize(value: str, root: Path) -> str:
    value = value.replace(str(root), '{JOB}')
    value = re.sub(r'\.wrapper-typed-sv-[^/]+', '.wrapper-typed-sv-{ID}', value)
    value = re.sub(r'verilator-port-evidence-[^/]+', 'verilator-port-evidence-{ID}', value)
    return value


def _preflight() -> dict[str, int]:
    memory = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert memory is not None
    available = int(memory.group(1)) * 1024
    scratch = shutil.disk_usage('/tmp').free
    assert available >= 12 * 1024**3
    assert scratch >= 4 * 1024**3
    return {'mem_available_bytes': available, 'tmp_free_bytes': scratch}


@pytest.mark.skipif(os.environ.get('P2C_PICO_STAGED_REPEAT') != '1',
                    reason='explicit resource-gated real PicoRV32 staged repeat')
def test_pinned_pico_two_staged_jobs(tmp_path: Path):
    report_path = Path(os.environ['P2C_PICO_STAGED_REPORT'])
    report = {'foundation': 'd5565c2', 'jobs': [], 'comparison': None}
    try:
        for index in (1, 2):
            preflight = _preflight()
            root = tmp_path / f'job{index}'
            root.mkdir()
            config, source, selection, _, _ = _pico_inputs(root)
            source_file = source / 'picorv32.v'
            config_file = config / 'pico.json'
            source_hash = _digest(source_file.read_bytes())
            config_hash = _digest(config_file.read_bytes())
            plan_hash = _digest(contract_to_json(selection.plan))
            output = root / 'output'
            commands = []
            verdicts = []
            original_run = subprocess.run
            original_validate = main.validate_wrapper_simulation

            def capture(argv, *args, **kwargs):
                start = time.monotonic()
                result = original_run(argv, *args, **kwargs)
                stdout = result.stdout or ''
                stderr = result.stderr or ''
                if isinstance(stdout, str):
                    stdout = stdout.encode()
                if isinstance(stderr, str):
                    stderr = stderr.encode()
                commands.append({
                    'argv': list(map(str, argv)),
                    'normalized_argv': [_normalize(str(arg), root) for arg in argv],
                    'cwd': str(kwargs.get('cwd') or Path.cwd()),
                    'normalized_cwd': _normalize(str(kwargs.get('cwd') or Path.cwd()), root),
                    'returncode': result.returncode,
                    'elapsed_seconds': round(time.monotonic() - start, 3),
                    'stdout_sha256': _digest(stdout),
                    'stderr_sha256': _digest(stderr),
                    'stdout_tail': stdout.decode(errors='replace')[-1200:],
                    'stderr_tail': stderr.decode(errors='replace')[-1200:],
                    'scratch_bytes_after_call': sum(
                        path.stat().st_size for path in root.rglob('*') if path.is_file()
                    ),
                })
                return result

            def capture_verdict(*args, **kwargs):
                result = original_validate(*args, **kwargs)
                verdicts.append({key: result.get(key) for key in
                                 ('status', 'stage', 'signature_found', 'smoke_only', 'reason')})
                return result

            started = time.monotonic()
            error = None
            with mock.patch.object(subprocess, 'run', side_effect=capture), \
                 mock.patch.object(main, 'validate_wrapper_simulation',
                                   side_effect=capture_verdict):
                try:
                    main.build_wrapper(
                        str(config), 'pico', 0, 'unused', str(source), str(output),
                        False, False, typed_sv_direct=selection,
                        typed_sv_direct_validate=True,
                    )
                except Exception as caught:
                    error = f'{type(caught).__name__}: {caught}'
            wrapper = output / 'pico.sv'
            job = {
                'index': index, 'root': str(root), 'preflight': preflight,
                'source_sha256': source_hash, 'config_sha256': config_hash,
                'plan_sha256': plan_hash,
                'source_after_sha256': _digest(source_file.read_bytes()),
                'config_after_sha256': _digest(config_file.read_bytes()),
                'candidate_sha256': _digest(wrapper.read_bytes()) if wrapper.is_file() else None,
                'elapsed_seconds': round(time.monotonic() - started, 3),
                'sampled_peak_scratch_bytes': max(
                    (command['scratch_bytes_after_call'] for command in commands), default=0),
                'retained_scratch_bytes': sum(
                    path.stat().st_size for path in root.rglob('*') if path.is_file()),
                'verdicts': verdicts, 'commands': commands, 'error': error,
            }
            report['jobs'].append(job)
            assert source_hash == selection.expected_source_sha256
            assert job['source_after_sha256'] == source_hash
            assert job['config_after_sha256'] == config_hash
            assert error is None, error
            assert verdicts == [dict(status='pass', stage='runtime',
                                    signature_found=True, smoke_only=True,
                                    reason=verdicts[0]['reason'])]
            assert wrapper.is_file()
            assert commands and all(command['returncode'] == 0 for command in commands)
        first, second = report['jobs']
        for key in ('source_sha256', 'config_sha256', 'plan_sha256', 'candidate_sha256',
                    'verdicts'):
            assert first[key] == second[key], key
        normalized = lambda job: [
            (cmd['normalized_argv'], cmd['normalized_cwd'], cmd['returncode'])
            for cmd in job['commands']
        ]
        assert normalized(first) == normalized(second)
        report['comparison'] = 'equal pinned inputs, candidate, verdict and normalized commands'
    finally:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2) + '\n')

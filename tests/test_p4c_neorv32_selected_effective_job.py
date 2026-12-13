"""Model-free selected NEORV32 validation with an exact per-stage GHDL receipt."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from core.neorv32_record_binding import CONNECTIONS, GENERIC_VALUES, SOURCES, preflight


ROOT = Path(__file__).resolve().parents[1]
BENCH = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
SOURCE = BENCH / 'cores/neorv32'
CONFIG = BENCH / 'config/cores/neorv32.json'
WRAPPER = ROOT / 'tests/fixtures/p4c_neorv32_selected_wrapper.vhd'
CONFIG_SHA = '9077b2f91b1e5d154ed38bf36a9b173d4c19cc15c3b3a9529a7e9d720705efba'
WRAPPER_SHA = '64493e3971552f754a24c9d9334aef64a1d9127ef711342af9586e7f1d5fcc1c'
OVERLAY_SHA = '6ed1b6fda1278c3afea808fa2c7b697e90ed8554a1426a1028209cd0fe6c102b'
GHDL_SHA = '6e1c1ea01a4bb1238e146d81d1f45432e04e4bd265a495f95abab17143fe179d'
SOURCE_REV = '352535060d629fe2d268020e85b7959b83774581'
SOURCE_PINS = {
    'main.py': '65bdd7304600bafa41e1ca9c92de5aab83fd3d546fac4dfb90cbc272cc944c58',
    'core/hdl_process.py': 'b2fb1c8590b8269c84bbe366ccbce6aac965ac29250dd77888937fe9eee10c39',
    'internal/memory.vhd': '6860b343fbdfd45596bf18cde7c6bc8efa089d160bb90276bbe6bd4e94cce7c4',
    'internal/verification_top.vhd': '08b9ce18ae6b655025c697bc263d382780922b09eedf0f19726d4e0f2fec52dc',
    'internal/verification_tb.vhd': '953414c1de566c3873326f3dceb982aa7e717907d4f8be9343bfdff89140d4b5',
}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _argv() -> list[str]:
    return [
        sys.executable, str(ROOT / 'main.py'), '--validate', '-p', 'neorv32',
        '--wrapper-path', str(WRAPPER),
        *(item for relative, _ in SOURCES
          for item in ('--rtl-file', str(SOURCE / relative))),
        '--vhdl-standard', '08', '--vhdl-work-library', 'neorv32',
        '--second-memory',
    ]


def _preflight() -> dict:
    for relative, digest in SOURCE_PINS.items():
        assert _sha(ROOT / relative) == digest, relative
    assert _sha(CONFIG) == CONFIG_SHA
    assert _sha(WRAPPER) == WRAPPER_SHA
    assert _sha(BENCH / 'overlay/neorv32/wrappers/neorv32.vhd') == OVERLAY_SHA
    assert _sha(Path('/usr/bin/ghdl')) == GHDL_SHA
    revision = subprocess.run(['git', '-C', str(SOURCE), 'rev-parse', 'HEAD'],
                              capture_output=True, text=True, check=True).stdout.strip()
    assert revision == SOURCE_REV
    config = json.loads(CONFIG.read_text())
    assert preflight(config, 'neorv32', SOURCE, is_vhdl=True, generated_route=True)
    assert config['files'] == [relative for relative, _ in SOURCES]
    assert config['generic_map'] == GENERIC_VALUES
    assert config['connections'] == CONNECTIONS
    for relative, digest in SOURCES:
        assert _sha(SOURCE / relative) == digest
    wrapper_text = WRAPPER.read_text()
    assert wrapper_text.count('u_processor : entity neorv32.neorv32_cpu') == 1
    generic_section = wrapper_text.split('  generic map (\n', 1)[1].split('\n  )\n  port map (', 1)[0]
    actuals = [line.strip().rstrip(',') for line in generic_section.splitlines()]
    expected = [f'{name} => {str(value).lower() if isinstance(value, bool) else value}'
                for name, value in GENERIC_VALUES.items()]
    assert actuals == expected
    for name, expression in CONNECTIONS.items():
        assert len(re.findall(rf'\b{re.escape(name)}\s*=>\s*{re.escape(expression)}(?=[,\s])',
                              wrapper_text)) == 1, name
    assert str(BENCH / 'overlay/neorv32/wrappers/neorv32.vhd') not in _argv()
    assert _argv().count('--rtl-file') == 20
    current_head = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'],
                                  capture_output=True, text=True, check=True).stdout.strip()
    return {'foundation': current_head, 'config_sha256': CONFIG_SHA,
            'wrapper_sha256': WRAPPER_SHA, 'historical_overlay_sha256': OVERLAY_SHA,
            'ghdl_sha256': GHDL_SHA, 'source_revision': revision,
            'source_files': [{'path': str(SOURCE / relative), 'sha256': digest}
                             for relative, digest in SOURCES],
            'source_pins': SOURCE_PINS, 'generic_actual_count': len(actuals),
            'connection_count': len(CONNECTIONS), 'public_validate_argv': _argv()}


def test_selected_job_preflight_is_source_pinned():
    receipt = _preflight()
    assert receipt['generic_actual_count'] == 47
    assert receipt['connection_count'] == 13
    assert receipt['foundation'] == subprocess.run(
        ['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], capture_output=True,
        text=True, check=True).stdout.strip()


def test_saved_job_receipt_keeps_original_source_pins():
    saved = json.loads((ROOT / 'docs/p4c-neorv32-selected-effective-job-2026-12-12.json').read_text())
    assert saved['foundation'] == '6cf791f'
    assert saved['source_pins']['main.py'] == (
        '8851b66e2fb9ce1a1723a41c63e297e88a513e61f7b4c5fafe4f3d903077a295')
    assert saved['source_pins']['core/hdl_process.py'] == (
        'b37da2fa596a805e09b78e6ff63b4a0d366c5ba2bd3df11f01c7fbf2be0925c8')
    assert saved['wrapper_sha256'] == WRAPPER_SHA
    assert len(saved['stages']) == 4 and all(stage['returncode'] == 0 for stage in saved['stages'])


SHIM = r'''#!/usr/bin/env python3
import hashlib
import json
import os
import pathlib
import subprocess
import sys

argv = ['/usr/bin/ghdl', *sys.argv[1:]]
inputs = []
for token in argv[1:]:
    path = pathlib.Path(token)
    if path.suffix.lower() in ('.vhd', '.vhdl') and path.is_file():
        inputs.append({'path': str(path.resolve()),
                       'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
result = subprocess.run(argv, capture_output=True, text=True)
record = {'argv': argv, 'returncode': result.returncode, 'input_files': inputs,
          'stdout': result.stdout, 'stderr': result.stderr}
with open(os.environ['P4C_GHDL_RECEIPT'], 'a', encoding='utf-8') as file:
    file.write(json.dumps(record) + '\n')
sys.stdout.write(result.stdout)
sys.stderr.write(result.stderr)
sys.exit(result.returncode)
'''


@pytest.mark.skipif(os.environ.get('RUN_P4C_NEORV32_SELECTED_JOB') != '1',
                    reason='bounded GHDL job requires shared Wrapper slot')
def test_current_selected_model_free_job_once(tmp_path: Path):
    receipt = _preflight()
    memory = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert memory and int(memory.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    shim_dir = tmp_path / 'bin'
    shim_dir.mkdir()
    shim = shim_dir / 'ghdl'
    shim.write_text(SHIM)
    shim.chmod(0o755)
    stages_path = tmp_path / 'ghdl_stages.jsonl'
    env = dict(os.environ, PATH=f'{shim_dir}:{os.environ["PATH"]}',
               P4C_GHDL_RECEIPT=str(stages_path))
    metric = tmp_path / 'time.txt'
    result = subprocess.run(
        ['/usr/bin/time', '-f', 'elapsed_s=%e peak_rss_kib=%M',
         '-o', str(metric), *_argv()],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=90,
    )
    (tmp_path / 'stdout.txt').write_text(result.stdout)
    (tmp_path / 'stderr.txt').write_text(result.stderr)
    stages = [json.loads(line) for line in stages_path.read_text().splitlines()] if stages_path.exists() else []
    receipt.update({'returncode': result.returncode, 'stdout': result.stdout,
                    'stderr': result.stderr, 'time': metric.read_text(),
                    'stages': stages,
                    'scratch_bytes': sum(p.stat().st_size for p in tmp_path.rglob('*') if p.is_file())})
    (tmp_path / 'checkpoint.json').write_text(json.dumps(receipt, indent=2) + '\n')
    assert len(stages) == 4, f'expected four actual GHDL stages, got {len(stages)}'
    assert [s['argv'][1] for s in stages] == ['-i', '-i', '-m', '-r']
    assert [next(x for x in s['argv'] if x.startswith('--work=')) for s in stages] == [
        '--work=neorv32', '--work=work', '--work=work', '--work=work']
    assert all(s['returncode'] == 0 for s in stages), stages
    assert [entry['sha256'] for entry in stages[0]['input_files']] == [digest for _, digest in SOURCES]
    second = stages[1]['input_files']
    assert len(second) == 4 and second[0]['sha256'] == WRAPPER_SHA
    assert second[1]['sha256'] == SOURCE_PINS['internal/memory.vhd']
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload['status'] == 'pass' and payload['signature_found'] is True
    assert payload['smoke_only'] is True

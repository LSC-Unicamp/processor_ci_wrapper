"""Run pinned F03x/T02x main.py jobs with explicit GHDL flag compatibility."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import logging
import re
import subprocess
import sys
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock


CASES = ('F03x', 'T02x')


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run_case(root: Path, name: str, shared: Path) -> dict:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import main
    from core import hdl_process

    rv = root / 'RV-Bench'
    original = rv / 'config' / 'cores' / f'{name}.json'
    config = json.loads(original.read_text())
    execution_config = json.loads((shared / name / 'config' / f'{name}.json').read_text())
    source = shared / name / 'source'
    output = shared / name / 'output'
    output.mkdir()
    build = shared / name / 'build'
    overlay = rv / 'overlay' / name / 'wrappers' / f'{name}.vhd'
    calls = []
    captured_result = {}
    real_capture = hdl_process._run_capture
    real_validate = hdl_process.validate_wrapper_simulation

    def capture(command, cwd, env=None, timeout=None):
        completed = real_capture(command, cwd, env=env, timeout=20)
        calls.append({
            'argv': list(map(str, command)), 'cwd': str(cwd),
            'returncode': completed.returncode,
            'stdout_tail': completed.stdout or '',
            'stderr_tail': completed.stderr or '',
        })
        return completed

    def validate(*args, **kwargs):
        result = real_validate(*args, **kwargs)
        captured_result.update(result)
        return result

    logging.disable(logging.CRITICAL)
    with mock.patch.object(main, 'BUILD_DIR', build), \
            mock.patch.object(hdl_process, 'BUILD_DIR', build), \
            mock.patch.object(hdl_process, '_run_capture', side_effect=capture), \
            mock.patch.object(hdl_process, 'validate_wrapper_simulation', side_effect=validate):
        try:
            main.build_wrapper(
                config=str(shared / name / 'config'), processor=name,
                context=10, model='unused', processor_path=str(source),
                output=str(output), convert=False, format=False,
                vhdl_overlay=str(overlay) if name == 'F03x' else None,
                ghdl_omit_verilator_latches=True,
                ghdl_pipelined_wishbone_generic=True,
            )
        except subprocess.CalledProcessError:
            if not captured_result:
                raise

    rendered = output / f'{name}.vhd'
    harness = build / 'verification_top.vhd'
    rendered_text = rendered.read_text() if rendered.exists() else ''
    harness_text = harness.read_text() if harness.exists() else ''
    replacements = ((str(source), '{SOURCE_ROOT}'),
                    (str(build), '{BUILD_DIR}'),
                    (str(output), '{OUTPUT_DIR}'),
                    (str(Path(__file__).resolve().parents[1]), '{WRAPPER_ROOT}'))

    def normalize(value: str) -> str:
        for old, new in replacements:
            value = value.replace(old, new)
        return value

    for call in calls:
        call['argv'] = [normalize(token) for token in call['argv']]
        call['cwd'] = normalize(call['cwd'])
        call['stdout_tail'] = normalize(call['stdout_tail'])[-500:]
        call['stderr_tail'] = normalize(call['stderr_tail'])[-500:]
    selected = [token.removeprefix('{SOURCE_ROOT}/')
                for call in calls if call['argv'][:2] == ['ghdl', '-i']
                for token in call['argv'] if token.startswith('{SOURCE_ROOT}/')]
    return {
        'config_sha256': _sha(original),
        'source_revision': subprocess.run(
            ['git', 'rev-parse', 'HEAD'], cwd=rv / 'cores' / name,
            capture_output=True, text=True, check=True, timeout=10,
        ).stdout.strip(),
        'patch_sha256': _sha(rv / config['patch']),
        'top_module': config['top_module'],
        'authored_connections': config.get('connections'),
        'effective_connections': execution_config.get('connections'),
        'clock_en_binding_observation': (
            {
                'authored': config['connections']['clock_en_i'],
                'generated': 'clk_core' if re.search(
                    r'\bclock_en_i\s*=>\s*clk_core\b', rendered_text
                ) else 'other',
                'pinned_overlay': "'1'",
            } if name == 'T02x' else None
        ),
        'authored_files': config['files'],
        'selected_files': selected,
        'authored_extra_flags': config['extra_flags'],
        'effective_extra_flags': [flag for flag in config['extra_flags']
                                  if flag != '--latches'],
        'simulation_extra_flags': config.get('simulation_extra_flags', []),
        'effective_simulation_extra_flags': [
            flag for flag in config.get('simulation_extra_flags', [])
            if flag != '-DPIPELINED_WISHBONE'
        ],
        'selected_vhdl_generic_map': {'PIPELINED_WISHBONE': True},
        'wrapper_declares_pipelined_generic': bool(re.search(
            r'\bPIPELINED_WISHBONE\s*:\s*boolean\b', rendered_text, re.IGNORECASE,
        )),
        'harness_forwards_pipelined_true': bool(re.search(
            r'\bPIPELINED_WISHBONE\s*=>\s*true\b', harness_text, re.IGNORECASE,
        )),
        'harness_has_dual_memory_ports': all(
            name in harness_text for name in ('data_mem_cyc', 'data_mem_data_in', 'data_mem_ack')
        ),
        'harness_sha256': _sha(harness) if harness.exists() else None,
        'wrapper_selection': 'pinned_overlay' if name == 'F03x' else 'generated',
        'overlay_sha256': _sha(overlay) if name == 'F03x' else None,
        'rendered_wrapper_sha256': _sha(rendered) if rendered.exists() else None,
        'status': captured_result.get('status'),
        'stage': captured_result.get('stage'),
        'signature_found': captured_result.get('signature_found'),
        'smoke_only': captured_result.get('smoke_only'),
        'reason_tail': normalize(captured_result.get('reason', '')[-500:]),
        'calls': calls,
    }


def main_cli() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--processor-ci-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.processor_ci_root.resolve()
    wrapper_root = Path(__file__).resolve().parents[1]
    baseline = json.loads((wrapper_root / 'docs' /
                           'legacy-wrapper-effective-input-baseline.json').read_text())['configs']
    with TemporaryDirectory(prefix='cfg02-klessydra-') as directory:
        shared = Path(directory)
        cases = {}
        for name in CASES:
            rv = root / 'RV-Bench'
            original = rv / 'config' / 'cores' / f'{name}.json'
            config = json.loads(original.read_text())
            assert _sha(original) == baseline[name]['config_sha256']
            source_checkout = rv / 'cores' / name
            revision = subprocess.run(
                ['git', 'rev-parse', 'HEAD'], cwd=source_checkout,
                capture_output=True, text=True, check=True, timeout=10,
            ).stdout.strip()
            assert revision == baseline[name]['source_git_revision']
            source = shared / name / 'source'
            source.mkdir(parents=True)
            archive = subprocess.run(
                ['git', 'archive', '--format=tar', revision], cwd=source_checkout,
                check=True, capture_output=True, timeout=20,
            ).stdout
            with tarfile.open(fileobj=io.BytesIO(archive), mode='r:') as tar:
                tar.extractall(source, filter='data')
            subprocess.run(['git', 'init', '-q'], cwd=source, check=True,
                           capture_output=True, timeout=10)
            for relative in config['files']:
                assert (source / relative).is_file(), relative
            execution_config = dict(config)
            execution_config['patch'] = str(rv / config['patch'])
            if name == 'T02x':
                authored_connections = config['connections']
                assert authored_connections['fetch_enable_i'] == "1'b1"
                reviewed_overlay = (rv / 'overlay' / name / 'wrappers' / f'{name}.vhd').read_text()
                assert "clock_en_i          => '1'" in reviewed_overlay
                assert "fetch_enable_i      => '1'" in reviewed_overlay
                execution_config['connections'] = dict(authored_connections)
                execution_config['connections']['fetch_enable_i'] = "'1'"
            checked_config = dict(execution_config)
            checked_config['patch'] = config['patch']
            if name == 'T02x':
                checked_config['connections'] = dict(checked_config['connections'])
                checked_config['connections']['fetch_enable_i'] = config['connections']['fetch_enable_i']
            assert checked_config == config
            config_dir = shared / name / 'config'
            config_dir.mkdir()
            (config_dir / f'{name}.json').write_text(json.dumps(execution_config))
            cases[name] = _run_case(root, name, shared)
            assert _sha(original) == baseline[name]['config_sha256']
            assert cases[name]['selected_files'] == config['files']
            assert cases[name]['authored_extra_flags'].count('--latches') == 1
            assert cases[name]['simulation_extra_flags'].count('-DPIPELINED_WISHBONE') == 1
            assert all('--latches' not in call['argv'] for call in cases[name]['calls'])
            assert all('-DPIPELINED_WISHBONE' not in call['argv'] for call in cases[name]['calls'])
            assert cases[name]['wrapper_declares_pipelined_generic']
            assert cases[name]['harness_forwards_pipelined_true']
            assert cases[name]['harness_has_dual_memory_ports']

        prior_t02x = json.loads((wrapper_root / 'docs' /
                                 'cfg02-wrapper-t02x-actual-job.json').read_text())
        old_current = prior_t02x['current']
        new_t02x = cases['T02x']
        old_wrapper = old_current['wrapper_text']
        old_literal = "fetch_enable_i      => 1'b1,"
        assert old_wrapper.count(old_literal) == 1
        expected_wrapper = old_wrapper.replace(old_literal, "fetch_enable_i      => '1',")
        assert new_t02x['rendered_wrapper_sha256'] == hashlib.sha256(
            expected_wrapper.encode()
        ).hexdigest()
        assert new_t02x['calls'][0]['argv'] == [
            token for token in old_current['commands'][0]['argv']
            if token not in ('--latches', '-DPIPELINED_WISHBONE')
        ]
        assert new_t02x['calls'][0]['cwd'] == old_current['commands'][0]['cwd']
        new_t02x['prior_current_argv_equal_except_selected_flags'] = True
        new_t02x['prior_current_wrapper_diff'] = "fetch_enable_i: 1'b1 -> '1' only"

    args.output.write_text(json.dumps({
        'kind': 'cfg02-klessydra-main-final-ghdl-jobs',
        'boundary': 'main.build_wrapper through real GHDL validation',
        'current_wrapper_base_commit': subprocess.run(
            ['git', 'rev-parse', 'HEAD'], cwd=wrapper_root, check=True,
            capture_output=True, text=True, timeout=10,
        ).stdout.strip(),
        'main_py_sha256': _sha(wrapper_root / 'main.py'),
        'tool': subprocess.run(['ghdl', '--version'], check=True,
                               capture_output=True, text=True,
                               timeout=10).stdout.splitlines()[0],
        'path_normalization': {
            '{SOURCE_ROOT}': 'disposable git archive of pinned source revision',
            '{BUILD_DIR}': 'disposable GHDL build directory',
            '{OUTPUT_DIR}': 'disposable selected/generated wrapper output',
            '{WRAPPER_ROOT}': 'current Wrapper checkout',
        },
        'historical_references': {
            'F03x': 'docs/legacy-wrapper-effective-input-baseline.json (intercepted API only)',
            'T02x': 'docs/cfg02-wrapper-t02x-actual-job.json (equal failed frozen/current main jobs)',
        },
        'cases': cases,
    }, indent=2) + '\n')
    for name, case in cases.items():
        print(f'{name}: {case["status"]}/{case["stage"]}, calls={len(case["calls"])}')


if __name__ == '__main__':
    main_cli()

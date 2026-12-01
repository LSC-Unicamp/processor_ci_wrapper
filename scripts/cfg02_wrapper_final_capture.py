"""Capture the final Wrapper GHDL command boundary for three pinned VHDL configs.

This executes real source preparation, wrapper rendering and final command
construction. Interface mapping, core instance and subprocess outcomes are
isolated; the capture is not executable core validation or a new legacy baseline.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main
from core import hdl_process


CASES = ('NOEL-V', 'ReonV', 'neorv32')


def _normalize(command: list[str], *, source: Path, build: Path,
               output: Path) -> list[str]:
    return [str(token).replace(str(source), '{SOURCE_ROOT}')
            .replace(str(build), '{BUILD_DIR}')
            .replace(str(output), '{OUTPUT_DIR}') for token in command]


def capture(rv_root: Path, baseline: dict, load_legacy) -> dict:
    cases = {}
    historical_wrapper = json.loads((Path(__file__).resolve().parents[1] /
                                     'docs' / 'legacy-wrapper-effective-input-baseline.json')
                                    .read_text())['configs']
    for name in CASES:
        config_path = rv_root / 'config' / 'cores' / f'{name}.json'
        source = rv_root / 'cores' / name
        raw_bytes = config_path.read_bytes()
        raw = json.loads(raw_bytes)
        document = load_legacy(raw, config_key=name, adapter_version='cfg02-shadow')
        frozen = baseline['cases'][name]
        assert document.core_digest == frozen['canonical_sha256'], name
        assert document.raw.get('files') == frozen['present']['files'], name
        expected_paths = frozen['native']['normal_rtl']
        assert [item['file'] if isinstance(item, dict) else item
                for item in raw['files']] == expected_paths, name

        commands = []
        with TemporaryDirectory(prefix=f'cfg02-wrapper-{name}-') as directory:
            root = Path(directory)
            build = root / 'build'
            output = root / 'output'
            output.mkdir()

            def intercept(command, cwd, env=None, timeout=None):
                commands.append([str(token) for token in command])
                return subprocess.CompletedProcess(command, 0,
                                                   'Expected output reached', '')

            with mock.patch.object(main, 'extract_interface_and_memory_ports',
                                   return_value=(True, {'bus_type': 'Custom',
                                                        'memory_interface': 'Single'})), \
                    mock.patch.object(main, 'connect_interfaces', return_value={}), \
                    mock.patch.object(main, 'generate_instance_vhdl',
                                      return_value=('u_processor : entity work.stub port map ();',
                                                    [], [], [], [])), \
                    mock.patch.object(hdl_process, 'BUILD_DIR', str(build)), \
                    mock.patch.object(hdl_process, '_run_capture', side_effect=intercept):
                main._build_wrapper(str(config_path.parent), name, 10, 'unused',
                                    str(source), str(output), False, False)

            normalized = [_normalize(command, source=source, build=build,
                                     output=output) for command in commands]

        observed = []
        for command in normalized:
            if command[:2] != ['ghdl', '-i']:
                continue
            library = next(token.removeprefix('--work=') for token in command
                           if token.startswith('--work='))
            observed.extend({'file': token.removeprefix('{SOURCE_ROOT}/'),
                             'library': library}
                            for token in command if token.startswith('{SOURCE_ROOT}/'))
        expected = [{'file': item['file'] if isinstance(item, dict) else item,
                     'library': (item.get('library') or raw.get('work_library') or 'work')
                     if isinstance(item, dict) else (raw.get('work_library') or 'work')}
                    for item in raw['files']]
        assert observed == expected, name
        assert all(f'--std={raw.get("language_version") or "08"}' in command
                   for command in normalized), name
        if name == 'neorv32':
            historical = historical_wrapper[name]
            assert historical['wrapper_selected_rtl'] == expected_paths
            assert '--work=work' in historical['commands_normalized'][0]
            assert '--work=neorv32' in normalized[0]
        cases[name] = {
            'config_sha256': hashlib.sha256(raw_bytes).hexdigest(),
            'core_digest': document.core_digest,
            'raw_states': {key: document.field_state(key) for key in
                           ('files', 'sim_files', 'source_files', 'work_library',
                            'language_version', 'generic_map')},
            'selected_sources': observed,
            'commands': normalized,
            'source_revision': subprocess.run(
                ['git', 'rev-parse', 'HEAD'], cwd=source, capture_output=True,
                text=True, check=True, timeout=10,
            ).stdout.strip(),
            'frozen_source_order_match': True,
            'frozen_file_library_match': True,
            'final_argv_historical_equality': (
                'known_neorv32_work_to_explicit_neorv32_drift'
                if name == 'neorv32' else 'no_historical_final_wrapper_argv'
            ),
        }
    return {
        'kind': 'cfg02-wrapper-final-command-projection',
        'status': 'intercepted_not_executed',
        'boundary': 'main.py source preparation through final GHDL argv',
        'limitations': ['NOEL-V/ReonV interface topology projected as Single',
                        'core instance mapping stubbed',
                        'GHDL subprocesses intercepted'],
        'cases': cases,
    }


def main_cli() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--processor-ci-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.processor_ci_root.resolve()
    sys.path.insert(0, str(root / 'processor_ci_configuration_contracts' / 'src'))
    from processor_ci_configuration_contracts import load_legacy

    baseline = json.loads((root / 'coordination' /
                           'cfg02-legacy-baseline-v1.json').read_text())
    report = capture(root / 'RV-Bench', baseline, load_legacy)
    args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    for name, entry in report['cases'].items():
        print(f'{name}: {len(entry["selected_sources"])} ordered sources, '
              f'{len(entry["commands"])} commands, '
              f'{entry["final_argv_historical_equality"]}')


if __name__ == '__main__':
    main_cli()

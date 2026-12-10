"""One bounded, read-only CLI validation of the frozen Ibex signature tuple.

The only persistent output is the JSON report passed with --report. The
Verilator recorder and main.py caller directory live in a temporary tree.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SAVED = ROOT / 'docs/cfg02-wrapper-ibex-main-actual-job.json'
DEFAULT_REPORT = ROOT / 'docs/p0c-ibex-validate-cli-2026-12-10.json'
DEFAULT_RV = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
CONFIG_REPO_REVISION = 'bc479527debe00bee704f16a86b2ae739114adad'
SOURCE_SET_SHA256 = '9a0eee8de07a23663291b39949ed6d703d1b35830de0fb46750a29f9863e1633'


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def command(args: list[str], *, cwd: Path | None = None, timeout: int = 10) -> str:
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True,
                          text=True, timeout=timeout).stdout.strip()


def snapshot(config: Path, wrapper: Path, source: Path, selected: list[str]) -> dict:
    digest = hashlib.sha256()
    files = {}
    for relative in selected:
        path = source / relative
        file_hash = sha(path)
        files[relative] = file_hash
        digest.update(relative.encode('utf-8') + b'\0' + bytes.fromhex(file_hash))
    return {'config_sha256': sha(config), 'wrapper_sha256': sha(wrapper),
            'selected_source_set_sha256': digest.hexdigest(),
            'selected_source_sha256': files}


def normalized_argv(argv: list[str], source: Path, build: Path,
                    root: Path) -> list[str]:
    replacements = ((str(build), '{BUILD_DIR}'),
                    (str(source), '{SOURCE_ROOT}'),
                    (str(root), '{WRAPPER_ROOT}'))
    output = []
    for index, token in enumerate(argv):
        if index == 0 and Path(token).name == 'verilator':
            # The temporary recorder is the executable for this invocation.
            # It execs the pinned real Verilator without changing arguments.
            output.append('verilator')
            continue
        for old, new in replacements:
            token = token.replace(old, new)
        output.append(token)
    return output


def run(rv: Path, report_path: Path) -> dict:
    saved = json.loads(SAVED.read_text())
    config = rv / 'config/cores/ibex.json'
    source = rv / 'cores/ibex'
    wrapper = rv / 'overlay/ibex/wrappers/ibex.sv'
    selected = saved['selected_compile_sources']
    saved_compile = saved['final_calls'][0]['argv']
    result = {
        'kind': 'p0c-ibex-validate-cli', 'reference': str(SAVED),
        'scope': 'one model-free main.py --validate signature smoke',
        'status': 'unavailable', 'reason': None,
        'pins': {}, 'before': None, 'after': None,
        'cli': {'argv': None, 'cwd': None, 'exit_code': None, 'stdout': None,
                'stderr_tail': None, 'result': None},
        'verilator': {'version': None, 'actual_argv': None,
                      'normalized_argv': None, 'saved_argv': saved_compile,
                      'comparison': 'unavailable'},
        'caller_artifacts': {'before': None, 'after': None, 'absent': None},
        'interpretation': {'signature': 'unknown', 'directed': 'unknown',
                           'isa_correctness': 'not established',
                           'p0c': 'open', 'cfg02': 'open'},
    }
    try:
        if saved['kind'] != 'cfg02-ibex-main-final-job' or len(selected) != 65:
            raise ValueError('saved final-job identity or selected 65-source count differs')
        if saved['selected_top'] != 'ibex_top' or saved['result'] != {
            'status': 'pass', 'stage': 'runtime', 'signature_found': True,
            'smoke_only': True,
        }:
            raise ValueError('saved top or accepted smoke result differs')
        raw = json.loads(config.read_text())
        config_revision = command(['git', 'rev-parse', 'HEAD'], cwd=rv)
        source_revision = command(['git', 'rev-parse', 'HEAD'], cwd=source)
        version = command(['verilator', '--version'])
        result['verilator']['version'] = version
        result['pins'].update({'config_repo_revision': config_revision,
                               'source_revision': source_revision,
                               'tool_version': version})
        if config_revision != CONFIG_REPO_REVISION or source_revision != saved['source_revision']:
            raise ValueError('config or source repository revision pin differs')
        if version != saved['tool']:
            raise ValueError('Verilator version pin differs')
        if raw['top_module'] != saved['selected_top'] or raw['language_version'] != saved['declared_language_version']:
            raise ValueError('config top or language pin differs')
        if raw['files'] != saved['base_files'] or raw['sim_files'] != saved['simulation_files']:
            raise ValueError('config base/simulation selections differ from saved job')
        if raw['two_memory'] is not True or raw['extra_flags'] != [] or raw['simulation_extra_flags'] != ['-DPIPELINED_WISHBONE']:
            raise ValueError('saved memory/extra flag profile cannot be reconstructed')
        if len(set(selected)) != 65 or any(Path(item).is_absolute() or '..' in Path(item).parts for item in selected):
            raise ValueError('selected source list is duplicate or escapes source root')
        expected_sources = [token.removeprefix('{SOURCE_ROOT}/') for token in saved_compile
                            if token.startswith('{SOURCE_ROOT}/') and token.endswith(('.sv', '.v'))]
        if selected != expected_sources:
            raise ValueError('saved selected source order differs from saved compile argv')
        include_tokens = [token for token in saved_compile if token.startswith('-I{SOURCE_ROOT}')]
        expected_includes = [f'-I{{SOURCE_ROOT}}/{item}' for item in raw['include_dirs']] + ['-I{SOURCE_ROOT}']
        if include_tokens != expected_includes or '-I{OUTPUT_DIR}' not in saved_compile:
            raise ValueError('saved final include order cannot be reconstructed')
        if saved_compile.count('-DPIPELINED_WISHBONE') != 1 or saved_compile[-2:] != [
            '-DENABLE_SECOND_MEMORY', '-DRVBENCH_DATA_MEM_WIDTH=32']:
            raise ValueError('saved final flag/memory profile cannot be reconstructed')
        if sha(config) != saved['config_sha256'] or sha(wrapper) != saved['overlay_sha256'] or sha(wrapper) != saved['rendered_wrapper_sha256']:
            raise ValueError('config or wrapper byte pin differs')
        for relative in selected:
            path = source / relative
            if not path.is_file():
                raise ValueError(f'missing selected source: {relative}')
            blob = command(['git', 'rev-parse', f'HEAD:{relative}'], cwd=source)
            working_blob = command(['git', 'hash-object', str(path)], cwd=source)
            if blob != working_blob:
                raise ValueError(f'selected source differs from pinned revision: {relative}')
        before = snapshot(config, wrapper, source, selected)
        result['before'] = before
        if before['selected_source_set_sha256'] != SOURCE_SET_SHA256:
            raise ValueError('selected source-set byte pin differs')
        result['pins']['selected_source_set_sha256'] = SOURCE_SET_SHA256
        real_verilator = shutil.which('verilator')
        if real_verilator is None:
            raise ValueError('Verilator executable unavailable')
        with tempfile.TemporaryDirectory(prefix='p0c-ibex-validate-') as temp:
            temp_root = Path(temp)
            caller = temp_root / 'caller'
            recorder = temp_root / 'recorder'
            bin_dir = temp_root / 'bin'
            caller.mkdir()
            recorder.mkdir()
            bin_dir.mkdir()
            result['caller_artifacts']['before'] = sorted(item.name for item in caller.iterdir())
            shim = bin_dir / 'verilator'
            shim.write_text('#!'+sys.executable+'\n'
                            'import json, os, sys\n'
                            'from pathlib import Path\n'
                            'Path(os.environ["P0C_VERILATOR_RECORD"]).write_text(json.dumps({"argv": sys.argv, "cwd": os.getcwd()}))\n'
                            'os.execv(os.environ["P0C_REAL_VERILATOR"], [os.environ["P0C_REAL_VERILATOR"], *sys.argv[1:]])\n')
            shim.chmod(0o755)
            record_path = recorder / 'compile-argv.json'
            argv = [sys.executable, str(ROOT / 'main.py'), '--validate',
                    '-p', 'ibex', '--wrapper-path', str(wrapper)]
            for relative in selected:
                argv += ['--rtl-file', str(source / relative)]
            for token in include_tokens:
                relative = token.removeprefix('-I{SOURCE_ROOT}')
                argv += ['--include-dir', str(source) + relative]
            argv += ['--extra-flag=-DPIPELINED_WISHBONE', '--second-memory',
                     '--memory-file', str(ROOT / 'internal/memory.hex'),
                     '--simulation-cycles', '4000', '--timeout', '250',
                     '--simulation-mode', 'compatibility']
            env = os.environ.copy()
            env['PATH'] = str(bin_dir) + os.pathsep + env.get('PATH', '')
            env['P0C_VERILATOR_RECORD'] = str(record_path)
            env['P0C_REAL_VERILATOR'] = real_verilator
            result['cli']['argv'] = argv
            result['cli']['cwd'] = str(caller)
            try:
                completed = subprocess.run(argv, cwd=caller, env=env,
                                           capture_output=True, text=True,
                                           timeout=300)
                result['cli']['exit_code'] = completed.returncode
                result['cli']['stdout'] = completed.stdout
                result['cli']['stderr_tail'] = completed.stderr[-4000:]
                try:
                    result['cli']['result'] = json.loads(completed.stdout)
                except json.JSONDecodeError:
                    result['reason'] = 'CLI stdout was not one JSON result'
            except subprocess.TimeoutExpired as exc:
                result['reason'] = 'single CLI invocation exceeded 300 seconds'
                result['cli']['stdout'] = (exc.stdout or b'').decode(errors='replace') if isinstance(exc.stdout, bytes) else exc.stdout
                result['cli']['stderr_tail'] = ((exc.stderr or b'').decode(errors='replace') if isinstance(exc.stderr, bytes) else (exc.stderr or ''))[-4000:]
            result['caller_artifacts']['after'] = sorted(item.name for item in caller.iterdir())
            result['caller_artifacts']['absent'] = result['caller_artifacts']['after'] == []
            if record_path.exists():
                actual = json.loads(record_path.read_text())
                actual_argv = actual['argv']
                build = Path(actual['cwd'])
                normalized = normalized_argv(actual_argv, source, build, ROOT)
                result['verilator']['actual_argv'] = actual_argv
                result['verilator']['normalized_argv'] = normalized
                differences = [{'index': i, 'saved': left, 'actual': right}
                               for i, (left, right) in enumerate(zip(saved_compile, normalized))
                               if left != right]
                expected_path_drift = [
                    ('{OUTPUT_DIR}/ibex.sv', str(wrapper)),
                    ('-I{OUTPUT_DIR}', f'-I{wrapper.parent}'),
                ]
                observed_pairs = [(item['saved'], item['actual']) for item in differences]
                classified = (len(saved_compile) == len(normalized) and
                              observed_pairs == expected_path_drift)
                result['verilator']['comparison'] = {
                    'same_length': len(saved_compile) == len(normalized),
                    'source_order_equal': [x for x in normalized if x.startswith('{SOURCE_ROOT}/') and x.endswith(('.sv', '.v'))] ==
                                          [x for x in saved_compile if x.startswith('{SOURCE_ROOT}/') and x.endswith(('.sv', '.v'))],
                    'differences': differences,
                    'classification': ('intentional_wrapper_location_only' if classified
                                       else 'unexpected_argv_drift'),
                    'reason': ('CLI uses the pinned canonical overlay rather than the saved '
                               'disposable output wrapper; the appended wrapper include '
                               'path follows the wrapper location.' if classified else
                               'Difference exceeds the two expected wrapper location tokens.'),
                }
            after = snapshot(config, wrapper, source, selected)
            result['after'] = after
            cli_result = result['cli']['result']
            if before != after:
                result['status'] = 'pin_changed'
                result['reason'] = 'canonical config, wrapper or selected source bytes changed during validation'
            elif not result['caller_artifacts']['absent']:
                result['status'] = 'caller_artifacts'
                result['reason'] = 'validation wrote into fresh caller cwd'
            elif cli_result is None:
                result['status'] = 'unavailable'
                result['reason'] = result['reason'] or 'CLI did not return structured JSON'
            else:
                result['status'] = 'observed'
                result['reason'] = 'single bounded CLI result captured'
                result['interpretation']['signature'] = ('smoke_only' if
                    cli_result.get('signature_found') and cli_result.get('smoke_only')
                    else 'not demonstrated')
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError,
            subprocess.TimeoutExpired) as exc:
        result['reason'] = f'{type(exc).__name__}: {exc}'
    report_path.write_text(json.dumps(result, indent=2) + '\n')
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rv-bench-root', type=Path, default=DEFAULT_RV)
    parser.add_argument('--report', type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args()
    result = run(args.rv_bench_root.resolve(), args.report.resolve())
    print(json.dumps({'status': result['status'], 'reason': result['reason'],
                      'report': str(args.report.resolve())}))
    sys.exit(0 if result['status'] == 'observed' else 1)


if __name__ == '__main__':
    main()

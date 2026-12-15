"""One bounded, model-free CLI validation of the pinned F03x wrapper.

Frozen P0-C / Phase 0 signature-smoke evidence only: this script prepares one
disposable private source copy, applies the authored F03x patch inside it with
the production ``main.temporary_config_patch`` helper, and invokes the existing
``main.py --validate`` route exactly once with explicit options. It never runs
build_wrapper, model inference or any extra program, never retries, and never
promotes: the result is smoke-level evidence, not ISA/real-core behavioral
qualification and not P0-C/M1/M2/P4-C or CFG-02 closure.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.f03x_checked_binding import (  # noqa: E402
    CONFIG_SHA, OVERLAY_SHA, PATCH_SHA, PREFIX, SOURCE_HASHES, SOURCE_REVISION,
)

DEFAULT_RV = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
RV_BENCH_REVISION = 'bc479527debe00bee704f16a86b2ae739114adad'
MEMORY_PIN = '5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec'
PATCH_REL = 'overlay/_repos/F03x/patches/F03x.patch'
CONFIG = DEFAULT_RV / 'config/cores/F03x.json'
PATCH = DEFAULT_RV / PATCH_REL
OVERLAY = DEFAULT_RV / 'overlay/F03x/wrappers/F03x.vhd'
MEMORY = DEFAULT_RV / 'tools/wrappers/internal/memory.hex'
SOURCE = DEFAULT_RV / 'cores/F03x'
REPORT = ROOT / 'docs/p0c-f03x-model-free-validate-2026-12-10.json'
CLI_TIMEOUT_SECONDS = 150  # outer subprocess budget; task cap is <=150s
GHDL_COMMAND_TIMEOUT = 110  # --timeout forwarded to the per-command validator
SIMULATION_CYCLES = 2000


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def expect_hash(label: str, path: Path, expected: str) -> str:
    """Return the actual SHA-256, raising ValueError on drift."""
    actual = sha(path)
    if actual != expected:
        raise ValueError(f'{label} SHA-256 drift: {actual}; expected {expected}')
    return actual


def command(args: list[str], *, cwd: Path, timeout: int = 30) -> str:
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True,
                          text=True, timeout=timeout).stdout.strip()


def selected_order() -> list[str]:
    """The nine pinned selected sources in authored order."""
    return [PREFIX + name for name in SOURCE_HASHES]


def pinned_sources() -> dict[str, str]:
    return {PREFIX + name: expected for name, expected in SOURCE_HASHES.items()}


def patch_targets(patch_path: Path) -> set[str]:
    """Relative paths the authored patch touches, from its diff headers."""
    text = patch_path.read_text(encoding='utf-8')
    return set(re.findall(r'^diff --git a/(\S+) b/', text, re.M))


def verify_config_profile(config_data: dict) -> None:
    """Reject any drift from the accepted authored F03x job profile."""
    if config_data.get('top_module') != 'klessydra_f0_3th_core':
        raise ValueError('F03x profile drift: unexpected top_module')
    if config_data.get('files') != selected_order():
        raise ValueError('F03x profile drift: selected source order differs')
    if config_data.get('patch') != PATCH_REL:
        raise ValueError('F03x profile drift: unexpected authored patch path')
    if config_data.get('simulation_extra_flags') != ['-DPIPELINED_WISHBONE']:
        raise ValueError('F03x profile drift: authored simulation flags differ')
    if config_data.get('language_version') != '08':
        raise ValueError('F03x profile drift: unexpected language_version')
    if (config_data.get('interface') or {}).get('memory_interface') != 'Dual':
        raise ValueError('F03x profile drift: unexpected memory_interface')
    if config_data.get('work_library') not in (None, 'work'):
        raise ValueError('F03x profile drift: unexpected work_library')


def verify_pins() -> dict:
    """Verify every accepted pin before any copy or build; return the pins."""
    pins: dict = {}
    # Execution identity: record the actual Wrapper HEAD; the frozen task's
    # accepted historical base is not an equality gate here.
    pins['wrapper_base_revision'] = command(['git', 'rev-parse', 'HEAD'], cwd=ROOT)
    pins['main_py_sha256'] = sha(ROOT / 'main.py')
    pins['python_version'] = sys.version.split()[0]
    ghdl_path = shutil.which('ghdl')
    if ghdl_path is None:
        raise ValueError('GHDL executable unavailable')
    pins['ghdl_path'] = ghdl_path
    pins['ghdl_version'] = command(['ghdl', '--version'], cwd=ROOT).splitlines()[0]
    pins['rv_bench_revision'] = command(['git', 'rev-parse', 'HEAD'], cwd=DEFAULT_RV)
    if pins['rv_bench_revision'] != RV_BENCH_REVISION:
        raise ValueError(f'RV-Bench revision drift: {pins["rv_bench_revision"]}; '
                         f'expected {RV_BENCH_REVISION}')
    pins['source_revision'] = command(['git', 'rev-parse', 'HEAD'], cwd=SOURCE)
    if pins['source_revision'] != SOURCE_REVISION:
        raise ValueError(f'F03x source revision drift: {pins["source_revision"]}; '
                         f'expected {SOURCE_REVISION}')
    pins['source_porcelain'] = command(['git', 'status', '--porcelain'], cwd=SOURCE)
    if pins['source_porcelain']:
        raise ValueError('F03x source tree is not clean; a disposable copy '
                         'would carry unrecorded drift')
    pins['config_sha256'] = expect_hash('config', CONFIG, CONFIG_SHA)
    pins['patch_sha256'] = expect_hash('patch', PATCH, PATCH_SHA)
    pins['overlay_sha256'] = expect_hash('overlay', OVERLAY, OVERLAY_SHA)
    pins['memory_image_sha256'] = expect_hash('memory image', MEMORY, MEMORY_PIN)
    config_data = json.loads(CONFIG.read_text())
    verify_config_profile(config_data)
    pins['selected_source_order'] = selected_order()
    pins['selected_source_sha256'] = {}
    for relative, expected in pinned_sources().items():
        pins['selected_source_sha256'][relative] = expect_hash(
            'selected source ' + relative, SOURCE / relative, expected)
    return pins


def snapshot_canonical() -> dict:
    result = {'config': sha(CONFIG), 'patch': sha(PATCH),
              'overlay': sha(OVERLAY), 'memory_image': sha(MEMORY)}
    result['selected_source_sha256'] = {rel: sha(SOURCE / rel)
                                        for rel in selected_order()}
    return result


def build_validation_argv(source_root: Path) -> list[str]:
    """The one frozen CLI invocation; no -D flag and no extra flags."""
    argv = [sys.executable, str(ROOT / 'main.py'), '--validate',
            '-p', 'F03x', '--wrapper-path', str(OVERLAY)]
    for relative in selected_order():
        argv += ['--rtl-file', str(source_root / relative)]
    argv += ['--vhdl-standard', '08', '--vhdl-work-library', 'work',
             '--vhdl-generic', 'PIPELINED_WISHBONE=true', '--second-memory',
             '--memory-file', str(MEMORY),
             '--simulation-cycles', str(SIMULATION_CYCLES),
             '--timeout', str(GHDL_COMMAND_TIMEOUT)]
    return argv


def bounded(argv: list[str], *, cwd: Path, timeout: int) -> dict:
    """Run one subprocess with a hard process-group kill on timeout."""
    process = subprocess.Popen(argv, cwd=cwd, start_new_session=True,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True)
    timed_out = False
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        os.killpg(process.pid, signal.SIGKILL)
        stdout, stderr = process.communicate()
    return {'argv': argv, 'cwd': str(cwd), 'returncode': process.returncode,
            'timed_out': timed_out, 'stdout': stdout, 'stderr': stderr}


def classify(report: dict) -> str:
    """Classify the recorded boundary without promoting a smoke result."""
    failure = report.get('failure_stage')
    if failure:
        return failure
    if report.get('canonical_bytes_unchanged') is False:
        return 'pin_changed'
    if (report.get('caller_artifacts') or {}).get('absent') is False:
        return 'caller_artifacts'
    result = (report.get('cli') or {}).get('result')
    if not isinstance(result, dict):
        return 'validation_unstructured'
    return 'validation_' + str(result.get('status') or 'unknown')


def persist(report: dict, report_path: Path) -> None:
    """Replace the report atomically before entering another fallible stage."""
    staged = report_path.with_suffix('.json.tmp')
    staged.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    staged.replace(report_path)


def run(report_path: Path) -> dict:
    report: dict = {
        'schema_version': 1,
        'kind': 'p0c-f03x-model-free-validate',
        'scope': ('one frozen P0-C/Phase 0 model-free main.py --validate signature '
                  'smoke of the pinned F03x wrapper on an independently prepared '
                  'disposable copy; not ISA/real-core behavioral qualification and '
                  'not P0-C/M1/M2/P4-C or CFG-02 closure'),
        'status': 'unavailable', 'reason': None, 'failure_stage': None,
        'diagnostic': None, 'one_real_cli_job': True, 'promoted': False,
        'p0c_closed': False, 'm1_closed': False, 'm2_closed': False,
        'p4c_closed': False, 'cfg02_closed': False, 'isa_claimed': False,
        'limits': {'real_cli_jobs': 1,
                   'subprocess_timeout_seconds': CLI_TIMEOUT_SECONDS,
                   'ghdl_per_command_timeout_seconds': GHDL_COMMAND_TIMEOUT,
                   'simulation_cycles': SIMULATION_CYCLES},
        'pins': None, 'pre_hashes': None, 'post_hashes': None,
        'post_revisions': None, 'canonical_bytes_unchanged': None,
        'patched_selected_sources': None, 'patch_provenance': None,
        'disposable': None, 'cli': None,
        'ghdl': {'version': None, 'path': None, 'exposed_final_command': None,
                 'exposed_status': None, 'exposed_stage': None,
                 'note': ('the structured validator result exposes only its '
                          'final executed command')},
        'caller_artifacts': {'before': None, 'after': None, 'absent': None},
        'interpretation': {'signature': 'unknown', 'directed': 'unknown',
                           'isa_correctness': 'not established',
                           'p0c': 'open', 'm1': 'open', 'm2': 'open',
                           'p4c': 'open', 'cfg02': 'open'},
    }
    phase = 'preflight'
    try:
        pins = verify_pins()
        report['pins'] = pins
        report['ghdl']['version'] = pins['ghdl_version']
        report['ghdl']['path'] = pins['ghdl_path']
        persist(report, report_path)
        report['pre_hashes'] = snapshot_canonical()
        persist(report, report_path)
        phase = 'preparation'
        temp_parent = '/var/tmp' if Path('/var/tmp').is_dir() else None
        with tempfile.TemporaryDirectory(prefix='p0c-f03x-model-free-',
                                         dir=temp_parent) as temp:
            root = Path(temp)
            source = root / 'source'
            shutil.copytree(SOURCE, source, symlinks=True)
            if not (source / '.git').is_dir():
                raise RuntimeError('disposable copy lost its internal .git directory')
            copy_revision = command(['git', 'rev-parse', 'HEAD'], cwd=source)
            copy_porcelain = command(['git', 'status', '--porcelain'], cwd=source)
            if copy_revision != SOURCE_REVISION or copy_porcelain:
                raise RuntimeError('disposable copy is not the pinned clean revision')
            cfg_dir = root / 'private-config' / 'cores'
            cfg_dir.mkdir(parents=True)
            shutil.copyfile(CONFIG, cfg_dir / 'F03x.json')
            if sha(cfg_dir / 'F03x.json') != CONFIG_SHA:
                raise RuntimeError('private config copy drifted')
            config_data = json.loads((cfg_dir / 'F03x.json').read_text())
            verify_config_profile(config_data)
            link = root / 'private-config' / 'comments' / config_data['patch']
            link.parent.mkdir(parents=True)
            link.symlink_to(PATCH)
            import main
            resolved_patch = main._resolve_patch_path(cfg_dir, config_data['patch'])
            if resolved_patch != PATCH.resolve():
                raise RuntimeError('patch resolution drifted from the canonical patch')
            report['disposable'] = {
                'root': str(root), 'source': str(source),
                'git_dir_present': True, 'revision': copy_revision,
                'porcelain_clean': True,
                'private_config': str(cfg_dir / 'F03x.json'),
                'private_config_sha256': sha(cfg_dir / 'F03x.json'),
                'resolved_patch': str(resolved_patch),
                'patch_resolution': ('main._resolve_patch_path via a private '
                                     'comments symlink to the canonical patch'),
            }
            persist(report, report_path)
            relative_order = selected_order()
            with main.temporary_config_patch(config_data, cfg_dir, source):
                patched = {rel: sha(source / rel) for rel in relative_order}
                patched_porcelain = command(['git', 'status', '--porcelain'],
                                            cwd=source).splitlines()
                report['patched_selected_sources'] = patched
                forwarded = [str(source / rel) for rel in relative_order]
                report['disposable']['forwarded_source_paths'] = forwarded
                argv = build_validation_argv(source)
                caller = root / 'caller'
                caller.mkdir()
                report['caller_artifacts']['before'] = sorted(
                    item.name for item in caller.iterdir())
                invocation = bounded(argv, cwd=caller,
                                     timeout=CLI_TIMEOUT_SECONDS)
                report['caller_artifacts']['after'] = sorted(
                    item.name for item in caller.iterdir())
                report['caller_artifacts']['absent'] = (
                    report['caller_artifacts']['after'] == [])
                report['cli'] = {
                    'argv': invocation['argv'], 'cwd': invocation['cwd'],
                    'returncode': invocation['returncode'],
                    'timed_out': invocation['timed_out'],
                    'stdout': invocation['stdout'],
                    'stderr_tail': invocation['stderr'][-4000:],
                    'result': None,
                }
                lines = invocation['stdout'].strip().splitlines()
                report['cli']['stdout_line_count'] = len(lines)
                if invocation['timed_out']:
                    report['failure_stage'] = 'validation_timeout'
                    report['reason'] = (f'single CLI invocation exceeded '
                                        f'{CLI_TIMEOUT_SECONDS} seconds')
                else:
                    try:
                        report['cli']['result'] = json.loads(
                            invocation['stdout'].strip())
                    except (json.JSONDecodeError, ValueError):
                        report['cli']['result'] = None
                        report['reason'] = ('CLI stdout was not one structured '
                                            'JSON result')
                persist(report, report_path)
            restored = {rel: sha(source / rel) for rel in relative_order}
            restored_porcelain = command(['git', 'status', '--porcelain'],
                                         cwd=source)
            pinned = pinned_sources()
            changed = sorted(rel for rel in relative_order
                             if patched[rel] != pinned[rel])
            targets = sorted(patch_targets(PATCH))
            report['patch_provenance'] = {
                'patch_targets': targets,
                'changed_private_files': changed,
                'changed_matches_patch_targets': changed == targets,
                'per_file': [{'path': rel, 'canonical_sha256': pinned[rel],
                              'patched_sha256': patched[rel],
                              'restored_sha256': restored[rel]}
                             for rel in relative_order],
                'patched_porcelain': patched_porcelain,
                'restored_porcelain': restored_porcelain,
                'restored_matches_pinned_hashes': restored == pinned,
                'statement': ('The difference between the prepared private source '
                              'bytes and the canonical bytes is the authored '
                              'F03x.patch applied only inside the disposable copy; '
                              'it is explicit intentional patch provenance, not a '
                              'CFG-02 equivalence claim.'),
            }
            report['disposable']['restored_selected_sources'] = restored
            report['disposable']['restored_porcelain'] = restored_porcelain
            if (not report['patch_provenance']['changed_matches_patch_targets']
                    or not report['patch_provenance']['restored_matches_pinned_hashes']):
                if report['failure_stage'] is None:
                    report['failure_stage'] = 'patch_provenance_mismatch'
                    report['reason'] = ('private patch provenance does not match the '
                                        'authored patch targets or restore')
    except Exception as error:  # any stage failure still persists a report
        report['diagnostic'] = f'{type(error).__name__}: {error}'
        if report['failure_stage'] is None:
            report['failure_stage'] = {
                'preflight': 'preflight_failed',
            }.get(phase, 'preparation_failed')
    finally:
        try:
            report['post_hashes'] = snapshot_canonical()
            report['canonical_bytes_unchanged'] = (
                report['post_hashes'] == report['pre_hashes']
                if report['pre_hashes'] is not None else None)
            report['post_revisions'] = {
                'rv_bench_revision': command(['git', 'rev-parse', 'HEAD'],
                                             cwd=DEFAULT_RV),
                'source_revision': command(['git', 'rev-parse', 'HEAD'],
                                           cwd=SOURCE),
                'wrapper_base_revision': command(['git', 'rev-parse', 'HEAD'],
                                                 cwd=ROOT),
            }
            if (report['pre_hashes'] is not None
                    and report['post_revisions'] != {
                        key: report['pins'][key]
                        for key in report['post_revisions']}):
                report['canonical_bytes_unchanged'] = False
        except (OSError, subprocess.CalledProcessError) as error:
            report['diagnostic'] = ((report['diagnostic'] or '') +
                                    f' | post-run rehash error: {type(error).__name__}: {error}')
        result = (report.get('cli') or {}).get('result')
        if isinstance(result, dict):
            report['ghdl'].update({'exposed_final_command': result.get('command'),
                                   'exposed_status': result.get('status'),
                                   'exposed_stage': result.get('stage')})
            signature_found = bool(result.get('signature_found'))
            smoke_only = bool(result.get('smoke_only'))
            report['interpretation']['signature'] = (
                'smoke_only' if signature_found and smoke_only else
                'signature_missing' if not signature_found else
                'not demonstrated')
            directed = result.get('directed_validation') or {}
            report['interpretation']['directed'] = str(
                directed.get('status') or 'unknown')
        report['status'] = classify(report)
        persist(report, report_path)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, default=REPORT)
    parser.add_argument('--authorized-repeat', action='store_true',
                        help='allow another real CLI job only with explicit '
                             'supervisor authorization')
    args = parser.parse_args()
    report_path = args.report.resolve()
    if report_path.exists() and not args.authorized_repeat:
        print(f'Existing one-attempt report prevents another real CLI job: '
              f'{report_path}', file=sys.stderr)
        return 2
    report = run(report_path)
    print(json.dumps({'status': report['status'], 'reason': report['reason'],
                      'diagnostic': report['diagnostic'],
                      'report': str(report_path)}))
    return 0 if report['status'].startswith('validation_') and \
        report['status'] != 'validation_unstructured' else 1


if __name__ == '__main__':
    raise SystemExit(main())

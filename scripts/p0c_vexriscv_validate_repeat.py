"""One pinned offline VexRiscv generator repeat, then model-free CLI validation."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

import p0c_vexriscv_isolated_check as accepted

ROOT = accepted.WRAPPER_ROOT
sys.path.insert(0, str(ROOT))
RV = accepted.RV_ROOT
OVERLAY = RV / 'overlay/vexriscv_minimal/wrappers/vexriscv_minimal.sv'
MEMORY = RV / 'tools/wrappers/internal/memory.hex'
REPORT = ROOT / 'docs/p0c-vexriscv-validate-repeat-2026-12-10.json'
EXPECTED = {
    'VexRiscv.v': '0b6dd294bea5df2f2eaaa1ef9d74a057843ea91fbc2af698c11fad660a85a741',
    'cpu0.yaml': 'ca3d163bab055381827226140568f3bef7eaac187cebd76878e0b63e9e442356',
}
OVERLAY_PIN = 'c1a20d4036eae74c05f35df3790a4e1d18ed8f875a9029eeea5211a6525b18a4'
MEMORY_PIN = '5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec'
ENV_KEYS = ('JAVA_HOME', 'PATH', 'RVBENCH_ROOT', 'RVBENCH_SBT_REPOSITORIES',
            'SBT_OPTS', 'COURSIER_CACHE', 'TMPDIR', 'HOME', 'XDG_CACHE_HOME')
FIRST_FAILURE = ROOT / 'docs/p0c-vexriscv-validate-repeat-first-failure-2026-12-10.json'
FIRST_FAILURE_SHA256 = 'fea766bbd7764aeeba60baba8577c5161540fc698faeffea308516e1ca68d981'


def persist(report: dict) -> None:
    """Replace the report atomically before entering another fallible stage."""
    staged = REPORT.with_suffix('.json.tmp')
    staged.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    staged.replace(REPORT)


def validation_argv(source: Path) -> list[str]:
    return [sys.executable, str(ROOT / 'main.py'), '--validate',
            '--processor', 'vexriscv_minimal', '--rtl-file', str(source / 'VexRiscv.v'),
            '--wrapper-path', str(OVERLAY), '--second-memory', '--memory-file', str(MEMORY),
            '--simulation-cycles', '4000', '--timeout', '110']


def classify(generator: dict | None, generated: dict | None, validation: dict | None) -> str:
    """Classify the recorded boundary without promoting a smoke result."""
    if generator is None:
        return 'unsupported_preflight'
    if generator.get('timed_out'):
        return 'preparation_timeout'
    if str(generator.get('diagnostic') or '').startswith('Unsupported preparation:'):
        return 'unsupported_preparation'
    if generator.get('returncode') != 0 or not generated or not all(generated.values()):
        return 'preparation_failed'
    if validation is None:
        return 'validation_not_run'
    if validation.get('timed_out'):
        return 'validation_timeout'
    result = validation.get('result')
    if not isinstance(result, dict):
        return 'validation_cli_failed'
    return 'validation_' + str(result.get('status', 'unknown'))


def bounded(argv: list[str], *, cwd: Path, env: dict[str, str], timeout: int) -> dict:
    process = subprocess.Popen(argv, cwd=cwd, env=env, start_new_session=True,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    timed_out = False
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        os.killpg(process.pid, signal.SIGKILL)
        stdout, stderr = process.communicate()
    return {'argv': argv, 'cwd': str(cwd), 'env': {k: env.get(k) for k in ENV_KEYS},
            'env_keys': sorted(env), 'returncode': process.returncode, 'timed_out': timed_out,
            'stdout': stdout, 'stderr': stderr}


def generator_child(source: Path, observation: Path) -> int:
    import core.preparation_isolation as isolation
    observed: dict = {'calls': []}
    original = subprocess.run

    def save() -> None:
        staged = observation.with_suffix('.json.tmp')
        staged.write_text(json.dumps(observed, indent=2, sort_keys=True) + '\n')
        staged.replace(observation)

    def observe(*args, **kwargs):
        argv = list(args[0]) if args else list(kwargs['args'])
        completed = original(*args, **kwargs)
        observed['calls'].append({'stage': 'probe' if argv[-1] == 'true' else 'generator',
                                  'argv': argv,
                                  'env': {k: kwargs['env'].get(k) for k in ENV_KEYS},
                                  'env_keys': sorted(kwargs['env']),
                                  'returncode': completed.returncode,
                                  'stdout': completed.stdout or '',
                                  'stderr': completed.stderr or ''})
        save()
        return completed

    isolation.subprocess.run = observe
    try:
        config = json.loads(accepted.CONFIG.read_text())
        completed = isolation.run_isolated_script(config['pre_script'], source)
        observed['returncode'] = completed.returncode
        observed['diagnostic'] = None if completed.returncode == 0 else (
            completed.stderr or completed.stdout or 'generator returned nonzero')[-4000:]
    except Exception as error:
        observed['returncode'] = 1
        observed['diagnostic'] = str(error)
    save()
    print(json.dumps(observed))
    return observed['returncode']


def run() -> dict:
    report: dict = {'schema_version': 1, 'scope': 'one frozen P0-C/M1 repeat and model-free validation',
                    'accepted_output_sha256': EXPECTED, 'promoted': False,
                    'p0c_closed': False, 'm1_closed': False, 'isa_claimed': False,
                    'generator_timeout_seconds': 300, 'validation_timeout_seconds': 120}
    paths = None
    try:
        config, paths = accepted.preflight()
        paths.update({'validation_overlay': OVERLAY, 'memory_image': MEMORY})
        report['pre_hashes'] = {name: accepted.digest(path) for name, path in paths.items()}
        for name, path, pin in (('validation overlay', OVERLAY, OVERLAY_PIN),
                                ('memory image', MEMORY, MEMORY_PIN)):
            if accepted.digest(path) != pin:
                raise RuntimeError(f'Unsupported preparation: {name} SHA-256 pin mismatch')
        manifest = json.loads((RV / 'config/generators/artifacts/vexriscv.json').read_text())
        report['locked_artifacts'] = len(manifest['artifacts'])
        if report['locked_artifacts'] != 274:
            raise RuntimeError('Unsupported preparation: artifact lock is not 274 entries')
        verify_env = {**os.environ, 'PYTHONPATH': 'src'}
        verify_argv = [sys.executable, '-m', 'rv_bench.generators.generator_artifacts', 'verify', 'vexriscv']
        verified = subprocess.run(verify_argv, cwd=RV, env=verify_env, capture_output=True,
                                  text=True, timeout=120, check=False)
        report['lock_verifier'] = {'argv': verify_argv, 'cwd': str(RV),
                                   'env': {'PYTHONPATH': 'src'}, 'returncode': verified.returncode,
                                   'stdout': verified.stdout.strip(), 'stderr': verified.stderr.strip()}
        if verified.returncode or verified.stdout.strip() != str(accepted.MIRROR):
            raise RuntimeError('Unsupported preparation: checksum-verified mirror unavailable: '
                               + (verified.stderr.strip() or verified.stdout.strip()))
        with tempfile.TemporaryDirectory(prefix='p0c-repeat-', dir='/var/tmp') as name:
            source = Path(name) / 'source'
            shutil.copytree(accepted.SOURCE, source, symlinks=True)
            import core.preparation_isolation as isolation
            isolation.check_source_links(source)
            old = source / 'VexRiscv.v'
            report['disposable_preexisting_verilog_sha256'] = accepted.digest(old)
            old.unlink(missing_ok=True)
            if old.exists():
                raise RuntimeError('Unsupported preparation: disposable old Verilog removal failed')
            report['disposable_old_verilog_removed'] = True
            boot = source / '.p0c-sbt-boot/scala-2.12.15/org.scala-sbt/sbt/1.6.0'
            boot.parent.mkdir(parents=True)
            shutil.copytree(Path.home() / '.sbt/boot/scala-2.12.15/org.scala-sbt/sbt/1.6.0', boot)
            java = Path('/usr/lib/jvm/java-17-openjdk')
            opts, coursier = accepted.sbt_disposable_options()
            env = os.environ.copy()
            env.update(JAVA_HOME=str(java), PATH=f'{java / "bin"}:{env.get("PATH", "")}',
                       RVBENCH_ROOT=str(RV), RVBENCH_SBT_REPOSITORIES=str(accepted.MIRROR / 'sbt.repositories'),
                       SBT_OPTS=opts, COURSIER_CACHE=coursier, TMPDIR='/tmp')
            env.pop('JAVA_OPTS', None)
            env.pop('JDK_JAVA_OPTIONS', None)
            report['generator_environment'] = {key: env.get(key) for key in ENV_KEYS}
            report['generator_environment_keys'] = sorted(env)
            report['sandbox_environment_overrides'] = {'HOME': '/tmp', 'TMPDIR': '/tmp',
                                                       'XDG_CACHE_HOME': '/tmp/.cache'}
            observation = Path(name) / 'generator-observation.json'
            argv = [sys.executable, str(Path(__file__).resolve()), '--generator-child',
                    str(source), str(observation)]
            report['generator_worker_argv'] = argv
            persist(report)
            child = bounded(argv, cwd=ROOT, env=env, timeout=300)
            report['generator_worker'] = child
            persist(report)
            try:
                observed = json.loads(observation.read_text()) if observation.is_file() else json.loads(child['stdout'])
            except json.JSONDecodeError:
                observed = {'returncode': child['returncode'],
                            'diagnostic': child['stderr'] or 'generator worker emitted no JSON'}
            observed['timed_out'] = child['timed_out']
            report['generator'] = observed
            persist(report)
            hashes = {item: accepted.digest(source / item) for item in EXPECTED}
            report['fresh_output_sha256'] = hashes
            report['repeat_matches_accepted'] = {item: hashes[item] == pin for item, pin in EXPECTED.items()}
            persist(report)
            if child['timed_out'] or observed['returncode'] != 0 or not all(hashes.values()):
                report['validation_skipped_reason'] = 'generator did not produce both fresh outputs successfully'
            else:
                validation_env = os.environ.copy()
                report['validation_argv'] = validation_argv(source)
                persist(report)
                invocation = bounded(report['validation_argv'], cwd=source, env=validation_env, timeout=120)
                report['validation'] = invocation
                persist(report)
                try:
                    invocation['result'] = json.loads(invocation['stdout'].strip())
                except json.JSONDecodeError:
                    invocation['result'] = None
                persist(report)
    except Exception as error:
        report['diagnostic'] = f'{type(error).__name__}: {error}'
    finally:
        if paths is not None:
            report['post_hashes'] = {name: accepted.digest(path) for name, path in paths.items()}
            report['canonical_byte_identical'] = report.get('pre_hashes') == report['post_hashes']
        report['status'] = classify(report.get('generator'), report.get('fresh_output_sha256'),
                                    report.get('validation'))
        validation = report.get('validation')
        if isinstance(validation, dict) and isinstance(validation.get('result'), dict):
            result = validation['result']
            report['validation_stage'] = result.get('stage')
            report['validation_command'] = result.get('command')
            report['smoke_only'] = result.get('smoke_only')
            report['signature_found'] = result.get('signature_found')
        persist(report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--generator-child', type=Path)
    parser.add_argument('observation', type=Path, nargs='?')
    parser.add_argument('--authorized-repeat', action='store_true')
    args = parser.parse_args()
    if args.generator_child is not None:
        if args.observation is None:
            parser.error('generator child requires observation path')
        return generator_child(args.generator_child, args.observation)
    if REPORT.exists() and not args.authorized_repeat:
        print(f'Existing one-attempt report prevents another generator run: {REPORT}', file=sys.stderr)
        return 2
    if args.authorized_repeat and accepted.digest(FIRST_FAILURE) != FIRST_FAILURE_SHA256:
        parser.error('first failure report was not preserved byte-for-byte')
    report = run()
    print(f"{report['status']}: {report.get('diagnostic', 'see report')}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

"""One bounded, offline P0-C VexRiscv preparation check. No promotion."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path


WRAPPER_ROOT = Path(__file__).resolve().parents[1]
RV_ROOT = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
LOCK = 'cdc44ec05ee764e92c6f56ad4c37c5a4b64a2b027139b49a027f66fb4836f824'
MIRROR = RV_ROOT / 'work/_generator_artifacts/vexriscv' / LOCK
CONFIG = RV_ROOT / 'config/cores/vexriscv_minimal.json'
SOURCE = RV_ROOT / 'cores/VexRiscv'
WRAPPER = RV_ROOT / 'overlay/VexRiscv/wrappers/VexRiscv.sv'
REPORT = WRAPPER_ROOT / 'docs/p0c-vexriscv-isolated-run-2026-12-10.json'
PINS = {
    'config': 'ad41022cb554b0855e67dcd3a0bef48afba563229eb0e247d352bdae35d49a77',
    'lock': LOCK,
    'repositories': '2b54b420a46ff19945859f3c32ea77c1872399fde185b1dfc7be8ca89dad2de1',
    'wrapper': '1cce102e1351953278c6c8d1e631e098e4901ba53e58f3f97c7279480956f7f9',
}
SOURCE_PINS = {
    'VexRiscv.scala': '46f33ef67ab301f273373077340242af97270b27ee5b29f06fa7a762f9c4fd2b',
    'Pipeline.scala': 'adc211106f0288cf8815120d935f786eeeefe596e1da3ceba57241c45567eaeb',
    'Services.scala': '9bc2a71c77958461285990be2187367134db5a2ea33ea8fab39a0585b4c96321',
    'Stage.scala': '0d8210ce9fbcdb3e8f320a9864b1f527701dc99e9306ae4d908bfe4cf2b9ec3d',
    'GenSmallest.scala': 'ac2f25ab577bbfc9af74d2ab4d95da292b0cb18f76a8b6dd593d3a31f397dfdb',
    'IBusSimplePlugin.scala': 'd8dfb93b68e3a54b00cbc95590add1297a8b8b6ed4f41cd50649199600a46d1a',
    'DBusSimplePlugin.scala': '97123cb29cbd7b76524f210e8eaa7b19cafe9f53bd7178b934ebe4ae647245d8',
    'CsrPlugin.scala': '9f9b31bf0eada3e530ef619fd07a87042eea65ee841707ebee3ef91f5897b7b8',
    'DecoderSimplePlugin.scala': '09dd76fb7d3b94dcfa76801ccdb9a342f9a833438f977f39579185cdf44e9a0a',
    'RegFilePlugin.scala': '01eb23f2af97c2c3491ae5897ddf6c1725ff841dd0b8f81c65a5091981f64ccb',
    'IntAluPlugin.scala': '5562f0b3923b53861d4d29ca15a8e1b29950652f435c322921da67da89e29223',
    'SrcPlugin.scala': '726492033173bb3e731da7fa6374ae510db2b13c4916e84a224d467586dd0c17',
    'ShiftPlugins.scala': '6601ea67c8926ed0cb0ec6c83a6a7b8d056475c9e19cf484bc1458f640aba057',
    'HazardSimplePlugin.scala': '04b8481534413c280100c3f192ef3b6bc532dc8bc98b2b134fec557ca2a598b0',
    'BranchPlugin.scala': '6f5a7918f9be409aa0a4085325eb5f97b85b62ef4907ea241f082836b3cf1e86',
    'YamlPlugin.scala': '9cfafe0111c92a6c8f7bf722e604357c2aeeee9061e765889b0beccc51383183',
}


def digest(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def tracked_paths(config: dict) -> dict[str, Path]:
    paths = {'config': CONFIG, 'wrapper': WRAPPER,
             'ignored_canonical_verilog': SOURCE / 'VexRiscv.v'}
    paths.update({f'scala/{name}': SOURCE / name for name in config['source_files']})
    return paths


def classify(diagnostic: str | None, *, attempted: bool, timed_out: bool = False,
             generated: bool = False, validator_reached: bool = False) -> str:
    if not attempted:
        return 'unsupported_preflight'
    if diagnostic and ('Unsupported preparation:' in diagnostic or
                       'failed to create lock file' in diagnostic and 'Read-only file system' in diagnostic):
        return 'unsupported_preparation'
    if timed_out:
        return 'preparation_timeout'
    if diagnostic and not generated:
        return 'preparation_failed'
    if diagnostic:
        return 'post_preparation_failed' if not validator_reached else 'validation_failed'
    return 'completed' if validator_reached else 'preparation_only'


def preflight() -> tuple[dict, dict[str, Path]]:
    if subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=RV_ROOT,
                      capture_output=True, text=True, check=True).stdout.strip() != 'bc479527debe00bee704f16a86b2ae739114adad':
        raise RuntimeError('Unsupported preparation: RV-Bench revision pin mismatch')
    if subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=SOURCE,
                      capture_output=True, text=True, check=True).stdout.strip() != '2130484fe93c04edc0f17a4991108fdef9db89b3':
        raise RuntimeError('Unsupported preparation: source revision pin mismatch')
    config = json.loads(CONFIG.read_text())
    paths = tracked_paths(config)
    for name, path, expected in (
        ('config', CONFIG, PINS['config']), ('lock', RV_ROOT / 'config/generators/artifacts/vexriscv.json', PINS['lock']),
        ('repositories', MIRROR / 'sbt.repositories', PINS['repositories']),
        ('wrapper', WRAPPER, PINS['wrapper']),
    ):
        if digest(path) != expected:
            raise RuntimeError(f'Unsupported preparation: {name} SHA-256 pin mismatch: {path}')
    if len(config['source_files']) != 16 or config['pre_script'] != ('sbt -Dsbt.repository.config="${RVBENCH_SBT_REPOSITORIES:-$RVBENCH_ROOT/config/generators/sbt-maven.repositories}" -Dsbt.override.build.repos=true "runMain vexriscv.demo.GenSmallest"'):
        raise RuntimeError('Unsupported preparation: authored config shape or pre_script changed')
    if {Path(name).name for name in config['source_files']} != set(SOURCE_PINS):
        raise RuntimeError('Unsupported preparation: Scala source set pin mismatch')
    for name in config['source_files']:
        if digest(SOURCE / name) != SOURCE_PINS[Path(name).name]:
            raise RuntimeError(f'Unsupported preparation: Scala source SHA-256 pin mismatch: {name}')
    for command in ('bwrap', 'sbt'):
        if shutil.which(command) is None:
            raise RuntimeError(f'Unsupported preparation: {command} unavailable')
    java_home = Path('/usr/lib/jvm/java-17-openjdk')
    if not (java_home / 'bin/java').is_file():
        raise RuntimeError('Unsupported preparation: Java 17 unavailable')
    boot = Path.home() / '.sbt/boot/scala-2.12.15/org.scala-sbt/sbt/1.6.0'
    if not boot.is_dir() or not any(boot.glob('*.jar')):
        raise RuntimeError('Unsupported preparation: pinned sbt 1.6.0 boot cache unavailable')
    return config, paths


def sbt_disposable_options() -> tuple[str, str]:
    """Paths resolve relative to the inner source copy, bwrap's writable cwd."""
    options = ('-Dsbt.boot.directory=.p0c-sbt-boot '
               '-Dsbt.ivy.home=.p0c-ivy '
               '-Dsbt.global.base=.p0c-global '
               '-Dcoursier.cache=.p0c-coursier')
    return options, '.p0c-coursier'


def wrapper_execution_identity() -> dict[str, str | None]:
    return {
        'head': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=WRAPPER_ROOT,
                               capture_output=True, text=True, check=True).stdout.strip(),
        'script_sha256': digest(Path(__file__).resolve()),
        'main_sha256': digest(WRAPPER_ROOT / 'main.py'),
        'preparation_isolation_sha256': digest(WRAPPER_ROOT / 'core/preparation_isolation.py'),
    }


def child(source_copy: Path, output: Path, observation: Path) -> int:
    sys.path.insert(0, str(WRAPPER_ROOT))
    import main  # noqa: PLC0415
    import core.preparation_isolation as isolation  # noqa: PLC0415

    original_run = subprocess.run
    state: dict = {'bwrap_calls': [], 'generated': {}, 'validator_reached': False}

    def save() -> None:
        observation.write_text(json.dumps(state, indent=2, sort_keys=True) + '\n')

    def observed_run(*args, **kwargs):
        argv = list(args[0]) if args else list(kwargs['args'])
        result = original_run(*args, **kwargs)
        if Path(argv[0]).name == 'bwrap':
            stage = 'probe' if argv[-1] == 'true' else 'generator'
            state['bwrap_calls'].append({'stage': stage, 'argv': argv,
                                         'returncode': result.returncode,
                                         'stderr': (result.stderr or '')[-8000:],
                                         'stdout': (result.stdout or '')[-8000:]})
            if stage == 'generator':
                root = Path(argv[argv.index('--chdir') + 1])
                state['generated'] = {name: digest(root / name) for name in ('VexRiscv.v', 'cpu0.yaml')}
            save()
        return result

    isolation.subprocess.run = observed_run
    # This observation hook does not alter the public build_wrapper path.
    original_validate = main.simulate_to_check

    def observed_validate(*args, **kwargs):
        state['validator_reached'] = True
        save()
        return original_validate(*args, **kwargs)

    main.simulate_to_check = observed_validate
    try:
        main.build_wrapper(config=str(CONFIG.parent), processor='vexriscv_minimal',
                           context=10, model='unused', processor_path=str(source_copy),
                           output=str(output), convert=False, format=False)
    except Exception as error:  # report exact public-path failure
        state['diagnostic'] = f'{type(error).__name__}: {error}'
        save()
        return 1
    state['diagnostic'] = None
    save()
    return 0


def run() -> dict:
    result: dict = {'schema_version': 1, 'scope': 'P0-C/M1 VexRiscv single bounded offline attempt',
                    'pins': PINS, 'attempted': False, 'promoted': False,
                    'network_unshared': True, 'timeout_seconds': 300}
    result['wrapper_execution'] = wrapper_execution_identity()
    config = None
    paths = None
    try:
        config, paths = preflight()
        result['pre_hashes'] = {name: digest(path) for name, path in paths.items()}
        manifest = json.loads((RV_ROOT / 'config/generators/artifacts/vexriscv.json').read_text())
        result['locked_artifacts'] = len(manifest['artifacts'])
        if result['locked_artifacts'] != 274:
            raise RuntimeError('Unsupported preparation: artifact lock is not 274 entries')
        verify_argv = [sys.executable, '-m', 'rv_bench.generators.generator_artifacts', 'verify', 'vexriscv']
        verified = subprocess.run(verify_argv, cwd=RV_ROOT, env={**os.environ, 'PYTHONPATH': 'src'},
                                  capture_output=True, text=True, timeout=120, check=False)
        result['lock_verifier'] = {'argv': verify_argv, 'returncode': verified.returncode,
                                   'stdout': verified.stdout.strip(), 'stderr': verified.stderr.strip()}
        if verified.returncode or verified.stdout.strip() != str(MIRROR):
            raise RuntimeError(f'Unsupported preparation: offline lock verifier failed: {verified.stderr.strip() or verified.stdout.strip()}')
        # bwrap mounts /tmp as tmpfs; source and output bind targets must live
        # below /var/tmp, as in the public Wrapper's own preparation path.
        with tempfile.TemporaryDirectory(prefix='p0c-vexriscv-', dir='/var/tmp') as scratch_name:
            scratch = Path(scratch_name)
            source_copy = scratch / 'source'
            shutil.copytree(SOURCE, source_copy, symlinks=True)
            copied_old = source_copy / 'VexRiscv.v'
            result['disposable_preexisting_verilog_sha256'] = digest(copied_old)
            copied_old.unlink(missing_ok=True)
            if copied_old.exists():
                raise RuntimeError('Unsupported preparation: disposable old Verilog removal failed')
            (scratch / 'output').mkdir()
            boot_dir = source_copy / '.p0c-sbt-boot'
            boot_target = boot_dir / 'scala-2.12.15/org.scala-sbt/sbt/1.6.0'
            boot_target.parent.mkdir(parents=True)
            shutil.copytree(Path.home() / '.sbt/boot/scala-2.12.15/org.scala-sbt/sbt/1.6.0', boot_target)
            java_home = Path('/usr/lib/jvm/java-17-openjdk')
            env = os.environ.copy()
            sbt_options, coursier_cache = sbt_disposable_options()
            env.update(JAVA_HOME=str(java_home),
                       PATH=f'{java_home / "bin"}:{env.get("PATH", "")}',
                       RVBENCH_ROOT=str(RV_ROOT),
                       RVBENCH_SBT_REPOSITORIES=str(MIRROR / 'sbt.repositories'),
                       SBT_OPTS=sbt_options,
                       COURSIER_CACHE=coursier_cache,
                       TMPDIR='/tmp')
            env.pop('JAVA_OPTS', None)
            env.pop('JDK_JAVA_OPTIONS', None)
            result['environment'] = {key: env.get(key) for key in ('JAVA_HOME', 'PATH', 'RVBENCH_ROOT',
                'RVBENCH_SBT_REPOSITORIES', 'SBT_OPTS', 'COURSIER_CACHE', 'TMPDIR')}
            result['isolation_environment_overrides'] = {'HOME': '/tmp', 'TMPDIR': '/tmp', 'XDG_CACHE_HOME': '/tmp/.cache'}
            observation = scratch / 'observation.json'
            argv = [sys.executable, str(Path(__file__).resolve()), '--child', str(source_copy),
                    str(scratch / 'output'), str(observation)]
            result['worker_argv'] = argv
            result['attempted'] = True
            process = subprocess.Popen(argv, cwd=WRAPPER_ROOT, env=env, start_new_session=True,
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                stdout, stderr = process.communicate(timeout=300)
                result['worker_returncode'] = process.returncode
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                stdout, stderr = process.communicate()
                result['timed_out'] = True
                result['worker_returncode'] = process.returncode
            result['worker_stdout'] = stdout[-8000:]
            result['worker_stderr'] = stderr[-8000:]
            observed = json.loads(observation.read_text()) if observation.is_file() else {}
            result.update(observed)
            result['disposable_final_hashes'] = {name: digest(source_copy / name) for name in ('VexRiscv.v', 'cpu0.yaml')}
    except Exception as error:
        result['diagnostic'] = f'{type(error).__name__}: {error}'
    finally:
        if paths is not None:
            result['post_hashes'] = {name: digest(path) for name, path in paths.items()}
            result['canonical_byte_identical'] = result.get('pre_hashes') == result['post_hashes']
        result['status'] = classify(result.get('diagnostic'), attempted=result['attempted'],
                                    timed_out=result.get('timed_out', False),
                                    generated=bool(result.get('generated', {}).get('VexRiscv.v')),
                                    validator_reached=result.get('validator_reached', False))
        result['p0c_criterion_advanced'] = result['status'] == 'completed' and result.get('canonical_byte_identical', False)
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--child', nargs=3, metavar=('SOURCE', 'OUTPUT', 'OBSERVATION'))
    args = parser.parse_args()
    if args.child:
        return child(*(Path(item) for item in args.child))
    report = run()
    REPORT.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    print(f'{report["status"]}: {report.get("diagnostic", "no diagnostic")}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

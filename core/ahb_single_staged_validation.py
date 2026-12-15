"""Executable staged validation for one source-pinned AHB Single selection."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess


_ROOT = Path(__file__).resolve().parents[1]
_FIXTURES = _ROOT / 'core/fixtures'
_PINS = {
    False: {
        'source': '6fee3f159d8618f7dc0e1b8941ea5a7229a31c8f448f44ff5db18d33009f42f9',
        'bench': '8a520176d7af11b461756b43dc571e27e440a70ab8b2fa997b4c708c41e0467e',
        'candidate': '97659c1090ea307a65ad613055aaf573b1a7a409f2a49ed9e47902a955c4e1cb',
        'adapter': 'a4a642e3ab0aa94f13ebdd135855ffa0d98cd96ba46f2096e61f1144b02c2561',
        'marker': 'AHB_PUBLIC_SV_SINGLE_PASS write_samples=3 read_samples=2 ack=2 store=1122aa44 completed=1',
    },
    True: {
        'source': '51001520c3e394aeba2eb407f0ee8dd64c3a50ef139840aa30109462aea4d926',
        'bench': '2bdabad262e0c8e9d981c15ffa4b9dd2bd260eaea0f726851066ac7ae5984b18',
        'candidate': '7463735b0d01269fe1ad9bc1a969002e94f902d2d70f87b31db50f882351f449',
        'adapter': '7b29b14b49fea7906d8c9b6b1e367079c6f8462b17df480bd909931d215080ba',
        'marker': 'AHB_PUBLIC_VHDL_SINGLE_PASS write_samples=3 read_samples=2 ack=2 store=1122aa44 completed=1',
    },
}


def _sha(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise RuntimeError(f'AHB staged validation requires a regular file: {path}')
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run(argv: list[str], *, cwd: Path, timeout: int) -> subprocess.CompletedProcess[str]:
    process = subprocess.Popen(argv, cwd=cwd, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True,
                               start_new_session=True)
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        raise RuntimeError(f'AHB staged validation timeout: {argv[0]}') from exc
    return subprocess.CompletedProcess(argv, process.returncode, stdout, stderr)


def validate_staged_ahb_single(candidate: Path, validation_root: Path, *,
                               is_vhdl: bool,
                               source_files: tuple[Path, ...],
                               candidate_sha256: str | None = None,
                               adapter_path: Path | None = None,
                               adapter_sha256: str | None = None) -> dict[str, object]:
    """Run the exact one-store write/readback oracle on the staged wrapper.

    The selected source must be the one-file response-checking fixture. The
    source is passed from the public selection and compiled directly; the
    fixture copy here supplies an immutable expected-content pin only.
    """
    if type(is_vhdl) is not bool or len(source_files) != 1:
        raise RuntimeError('AHB staged validation requires one selected source and HDL kind')
    suffix = 'vhd' if is_vhdl else 'sv'
    pins = _PINS[is_vhdl]
    source = Path(source_files[0])
    bench = _FIXTURES / f'ahb_single_staged_tb.{suffix}'
    fixture_core = _FIXTURES / f'ahb_single_staged_core.{suffix}'
    adapter = (Path(adapter_path) if adapter_path is not None else
               _ROOT / f'internal/ahblite_to_wishbone.{suffix}')
    inputs = ((source, pins['source']), (fixture_core, pins['source']),
              (bench, pins['bench']), (candidate, candidate_sha256 or pins['candidate']),
              (adapter, adapter_sha256 or pins['adapter']))
    for path, expected in inputs:
        if _sha(path) != expected:
            raise RuntimeError(f'AHB staged validation input drift: {path}')
    mem = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    if (mem is None or int(mem.group(1)) < 12 * 1024 * 1024 or
            shutil.disk_usage(validation_root.parent).free < 4 * 1024**3):
        raise RuntimeError('AHB staged validation resource preflight failed')
    validation_root.mkdir(mode=0o700)
    if is_vhdl:
        ghdl = shutil.which('ghdl')
        if ghdl is None:
            raise RuntimeError('AHB staged validation requires GHDL')
        commands = [
            [ghdl, '-a', '--std=08', f'--workdir={validation_root}',
             str(adapter), str(source), str(candidate), str(bench)],
            [ghdl, '-e', '--std=08', f'--workdir={validation_root}', 'tb'],
            [ghdl, '-r', '--std=08', f'--workdir={validation_root}', 'tb',
             '--assert-level=error', '--stop-time=220ns'],
        ]
    else:
        verilator = shutil.which('verilator')
        if verilator is None:
            raise RuntimeError('AHB staged validation requires Verilator')
        obj = validation_root / 'obj'
        commands = [
            [verilator, '--binary', '--timing', '--Wno-fatal', '-j', '1',
             '-DSIMULATION', '--top-module', 'tb', '--Mdir', str(obj),
             str(bench), str(candidate), str(source), str(adapter)],
            [str(obj / 'Vtb')],
        ]
    records: list[dict[str, object]] = []
    for number, command in enumerate(commands):
        timer = validation_root / f'call{number}.time'
        timed = ['/usr/bin/time', '-f', 'elapsed_s=%e peak_rss_kib=%M',
                 '-o', str(timer), *command]
        result = _run(timed, cwd=validation_root,
                      timeout=180 if not is_vhdl and number == 0 else 30)
        record = {'argv': command, 'returncode': result.returncode,
                  'time': timer.read_text().strip(),
                  'stdout': result.stdout, 'stderr': result.stderr}
        records.append(record)
        (validation_root / 'result.json').write_text(
            json.dumps({'calls': records}, indent=2) + '\n')
        if result.returncode != 0:
            raise RuntimeError('AHB staged validation command failed: '
                               + (result.stdout + result.stderr)[-1200:])
    output = str(records[-1]['stdout']) + str(records[-1]['stderr'])
    if (output.count(pins['marker']) != 1 or
            (is_vhdl and output.count('AHB_PUBLIC_VHDL_CORE_COMPLETED') != 1) or
            'bounded watchdog' in output or
            '%Fatal' in output):
        raise RuntimeError('AHB staged validation response verdict missing or invalid')
    for path, expected in inputs:
        if _sha(path) != expected:
            raise RuntimeError(f'AHB staged validation input drift after run: {path}')
    report: dict[str, object] = {
        'status': 'pass', 'result': pins['marker'], 'calls': records,
        'scratch_bytes': sum(p.stat().st_size for p in validation_root.rglob('*') if p.is_file()),
    }
    (validation_root / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    return report

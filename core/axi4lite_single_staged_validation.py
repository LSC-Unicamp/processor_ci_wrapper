"""Executable validation of one pinned named AXI4-Lite Single SV wrapper."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess


_ROOT = Path(__file__).resolve().parents[1]
_CORE = _ROOT / 'core/fixtures/axi4lite_single_core.sv'
_CORE_SHA256 = '91b93fdb5018f2a8f49e4f115bce17e554ff4b62d5620e941f1be66959434368'
_BENCH = _ROOT / 'core/fixtures/axi4lite_single_tb.sv'
_BENCH_SHA256 = '2f0c59e2a0e80468b82c6414b95375b2fb29adcc3bec8ffab8018235a69a6bf9'
_ADAPTER = _ROOT / 'internal/axi4lite_to_wishbone.sv'
_ADAPTER_SHA256 = '0299553c5a0c6541094b4519e1a7b06b793638bf9e5af0c03500a74080a07238'
_CANDIDATE_SHA256 = '7b8afa4492c5d8009864ef557e079b3a78b57baa1e3f1133e621fa4b6c0fec7c'
_TOOL = Path('/usr/bin/verilator')
_TOOL_SHA256 = 'd74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9'
_PASS = re.compile(
    r'^PUBLIC_SV_OPTIN_READ_AFTER_WRITE_PASS aw=(\d+) w=(\d+) '
    r'write_wb=(\d+) write_ack=(\d+) b=(\d+) b_consume=(\d+) '
    r'ar=(\d+) read_wb=(\d+) read_ack=(\d+) r=(\d+) r_consume=(\d+) '
    r'held_b=(\d+) held_r=(\d+)$', re.MULTILINE)


def _digest(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise RuntimeError(f'AXI4-Lite Single validation requires a regular file: {path}')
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
        raise RuntimeError('AXI4-Lite Single validation timed out') from exc
    return subprocess.CompletedProcess(argv, process.returncode, stdout, stderr)


def validate_staged_axi4lite_single(
    candidate: Path, validation_root: Path, *, is_vhdl: bool,
    source_files: tuple[Path, ...],
) -> dict[str, object]:
    """Run the exact delayed-response write/read case against staged bytes.

    The public caller owns staging and promotion. This function accepts only
    the selected SV fixture; VHDL needs its own response-aware fixture.
    """
    if type(is_vhdl) is not bool or is_vhdl:
        raise ValueError('AXI4-Lite Single staged validation supports only pinned SV')
    if len(source_files) != 1:
        raise ValueError('AXI4-Lite Single staged validation requires exact selected source')
    pins = ((source_files[0], _CORE_SHA256), (_CORE, _CORE_SHA256), (_BENCH, _BENCH_SHA256),
            (_ADAPTER, _ADAPTER_SHA256), (_TOOL, _TOOL_SHA256),
            (candidate, _CANDIDATE_SHA256))
    for path, expected in pins:
        if _digest(path) != expected:
            raise RuntimeError(f'AXI4-Lite Single staged validation input drift: {path}')
    mem_kib = next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()
                   if line.startswith('MemAvailable:'))
    if mem_kib < 12 * 1024 * 1024 or shutil.disk_usage(validation_root.parent).free < 4 * 1024**3:
        raise RuntimeError('AXI4-Lite Single staged validation resource preflight failed')

    validation_root.mkdir(mode=0o700)
    obj = validation_root / 'obj'
    compile_argv = [str(_TOOL), '--binary', '--timing', '--Wno-fatal', '-j', '1',
                    '-DSIMULATION', '--top-module', 'tb', '--Mdir', str(obj),
                    str(_BENCH), str(candidate), str(source_files[0]), str(_ADAPTER)]
    compiled = _run(['/usr/bin/time', '-f', '%e %M', '-o',
                     str(validation_root / 'compile.time'), *compile_argv],
                    cwd=validation_root, timeout=90)
    (validation_root / 'compile.argv').write_text('\n'.join(compile_argv) + '\n')
    (validation_root / 'compile.stdout').write_text(compiled.stdout)
    (validation_root / 'compile.stderr').write_text(compiled.stderr)
    if compiled.returncode != 0:
        raise RuntimeError('AXI4-Lite Single staged compile failed: '
                           + (compiled.stderr or compiled.stdout)[-1200:])
    run_argv = [str(obj / 'Vtb')]
    run = _run(['/usr/bin/time', '-f', '%e %M', '-o',
                str(validation_root / 'run.time'), *run_argv],
               cwd=validation_root, timeout=15)
    (validation_root / 'run.argv').write_text('\n'.join(run_argv) + '\n')
    (validation_root / 'run.stdout').write_text(run.stdout)
    (validation_root / 'run.stderr').write_text(run.stderr)
    matches = list(_PASS.finditer(run.stdout))
    if run.returncode != 0 or '%Fatal' in run.stdout or len(matches) != 1:
        raise RuntimeError('AXI4-Lite Single staged run failed: '
                           + (run.stdout + run.stderr)[-1200:])
    times = list(map(int, matches[0].groups()))
    aw, w, write_wb, write_ack, b, b_consume, ar, read_wb, read_ack, r, r_consume, held_b, held_r = times
    if not (0 < aw < w < write_wb < write_ack < b <= b_consume < ar <
            read_wb < read_ack < r <= r_consume and held_b >= 3 and held_r >= 3):
        raise RuntimeError('AXI4-Lite Single staged response order differs')
    for path, expected in pins:
        if _digest(path) != expected:
            raise RuntimeError(f'AXI4-Lite Single staged validation input drift after run: {path}')
    return {'status': 'pass', 'result': matches[0].group(0),
            'compile_argv': compile_argv, 'run_argv': run_argv,
            'compile_time_rss': (validation_root / 'compile.time').read_text().strip(),
            'run_time_rss': (validation_root / 'run.time').read_text().strip(),
            'scratch_bytes': sum(p.stat().st_size for p in validation_root.rglob('*') if p.is_file())}

"""Bounded, model-free validation for the exact public Vex Dual simulation candidate."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess

from core import vexriscv_dual_admission as pin


_ROOT = Path(__file__).resolve().parents[1]
_BENCH = _ROOT / 'core/fixtures/vexriscv_dual_store_load_tb.sv'
_BENCH_SHA256 = '39339a89a91eb5be0d5499372a08587cf8519e70d01c50e0c4348eb78af0abe2'
_CANDIDATE_SHA256 = 'af1499bc47f9de177a48ba4a9c47745db7d82923ae5cee4152602a5838547a22'
_ENDPOINT = _ROOT / 'internal/vexriscv_wb_word30_endpoint.sv'
_ENDPOINT_SHA256 = '345f98d301fe16a8d707d7fca381258060244fe7b037fc0f731da0568d11d5f5'
_PASS = re.compile(
    r'^VEX_PUBLIC_DATA_PASS i_req=(\d+) i_ack=(\d+) d_req=(\d+) '
    r'd_ack=(\d+) cpu_d=(\d+) wb=(\d+) exec=(\d+) stored=([0-9a-f]{8})$',
    re.MULTILINE,
)
_I_LINE_PHASE = re.compile(
    r'^VEX_PUBLIC_I_LINE_PHASE_PASS beats=8 last_word=20000007 '
    r'last_byte=8000001c cti=111 bte=00$', re.MULTILINE,
)
_SPLIT_IMAGE = re.compile(
    r'^VEX_PUBLIC_SPLIT_IMAGE_PASS addr=80000000 '
    r'instruction=800000b7 data=12345678$', re.MULTILINE,
)


def _digest(path: Path) -> str:
    if not path.is_file() or path.is_symlink():
        raise RuntimeError(f'Vex staged validation requires a regular file: {path}')
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run(argv: list[str], *, timeout: int, cwd: Path) -> subprocess.CompletedProcess[str]:
    process = subprocess.Popen(argv, cwd=cwd, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True,
                               start_new_session=True)
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        raise RuntimeError(f'Vex staged validation timed out: {argv[0]}') from exc
    return subprocess.CompletedProcess(argv, process.returncode, stdout, stderr)


def validate_staged_vexriscv_dual(candidate: Path, build_root: Path, *,
                                 candidate_sha256: str | None = None,
                                 source_path: Path | None = None,
                                 endpoint_path: Path | None = None,
                                 endpoint_sha256: str | None = None) -> dict[str, object]:
    """Compile and run one pinned store/load program against the staged inode."""
    if (endpoint_path is None) != (endpoint_sha256 is None):
        raise RuntimeError('Vex staged endpoint override requires path and digest together')
    endpoint = endpoint_path if endpoint_path is not None else _ENDPOINT
    source = source_path if source_path is not None else pin._SOURCE
    from core.workflow.vex_publication import VARIANTS
    source_digest = _digest(source)
    if source_digest not in {row[0] for row in VARIANTS.values()}:
        raise RuntimeError('Vex staged source is outside the reviewed variants')
    endpoint_digest = endpoint_sha256 if endpoint_sha256 is not None else _ENDPOINT_SHA256
    pins = ((_BENCH, _BENCH_SHA256), (_ENDPOINT, _ENDPOINT_SHA256),
            (endpoint, endpoint_digest),
            (source, source_digest), (pin._TOOL, pin._TOOL_SHA256),
            (candidate, candidate_sha256 or _CANDIDATE_SHA256))
    for path, expected in pins:
        if _digest(path) != expected:
            raise RuntimeError(f'Vex staged validation input drift: {path}')
    mem_kib = next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()
                   if line.startswith('MemAvailable:'))
    if mem_kib < 12 * 1024 * 1024 or shutil.disk_usage(build_root.parent).free < 4 * 1024**3:
        raise RuntimeError('Vex staged validation resource preflight failed')

    build_root.mkdir(mode=0o700)
    obj = build_root / 'obj'
    compile_argv = [str(pin._TOOL), '--binary', '--timing', '-j', '1',
                    '-Wno-fatal', '--top-module', 'tb', '--Mdir', str(obj),
                    str(_BENCH), str(candidate), str(source), str(endpoint)]
    compiled = _run(['/usr/bin/time', '-f', '%e %M', '-o',
                     str(build_root / 'compile.time'), *compile_argv],
                    timeout=180, cwd=build_root)
    (build_root / 'compile.stdout').write_text(compiled.stdout)
    (build_root / 'compile.stderr').write_text(compiled.stderr)
    (build_root / 'compile.argv').write_text('\n'.join(compile_argv) + '\n')
    if compiled.returncode != 0:
        raise RuntimeError('Vex staged validation compile failed: '
                           + (compiled.stderr or compiled.stdout)[-1200:])
    run_argv = [str(obj / 'Vtb')]
    run = _run(['/usr/bin/time', '-f', '%e %M', '-o',
                str(build_root / 'run.time'), *run_argv],
               timeout=15, cwd=build_root)
    (build_root / 'run.stdout').write_text(run.stdout)
    (build_root / 'run.stderr').write_text(run.stderr)
    (build_root / 'run.argv').write_text('\n'.join(run_argv) + '\n')
    matches = list(_PASS.finditer(run.stdout))
    phase_matches = list(_I_LINE_PHASE.finditer(run.stdout))
    split_matches = list(_SPLIT_IMAGE.finditer(run.stdout))
    if (run.returncode != 0 or run.stderr or '%Fatal' in run.stdout or
            len(matches) != 1 or len(phase_matches) != 1 or
            len(split_matches) != 1):
        raise RuntimeError('Vex staged validation run failed: '
                           + (run.stdout + run.stderr)[-1200:])
    i_req, i_ack, d_req, d_ack, cpu_d, wb, execute = map(int, matches[0].groups()[:7])
    if (i_req < 8 or i_ack < 8 or (d_req, d_ack, cpu_d, wb) != (10, 10, 10, 1)
            or execute < 1 or int(matches[0].group(8), 16) != 42):
        raise RuntimeError('Vex staged validation response counts or final state differ')
    for path, expected in pins:
        if _digest(path) != expected:
            raise RuntimeError(f'Vex staged validation input drift after run: {path}')
    return {'status': 'pass', 'compile_argv': compile_argv, 'run_argv': run_argv,
            'result': matches[0].group(0),
            'instruction_phase': phase_matches[0].group(0),
            'split_image': split_matches[0].group(0),
            'compile_time_rss': (build_root / 'compile.time').read_text().strip(),
            'run_time_rss': (build_root / 'run.time').read_text().strip(),
            'scratch_bytes': sum(
                item.stat().st_size for item in build_root.rglob('*') if item.is_file())}

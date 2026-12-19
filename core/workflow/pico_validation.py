"""Response-aware oracle for the exact pinned PicoRV32 direct candidate."""

from __future__ import annotations

from dataclasses import asdict
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

from core import hdl_process
from core.wishbone_response_monitor import monitor, reconcile_accepted


_SOURCE_SHA = '0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622'
_CANDIDATE_SHA = 'ca6e1c13c2d981184f3708aaa09d7ccac533aec52c53c8b2621a212da86942b7'
_PERF_OVERLAY_SHA = '094d95ed676e5989dc1d28146ecb569b14baedd1f392e6d957bb40bcf7ff0d58'
_IMAGE_SHA = '3151d29731ebef8e61e850f6fc3c12b2f968c5189cd1528d09256fc1a0a3d8f7'
_TOOL_SHA = 'd74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9'
_STARTUP_SHA = '335099464f72ea92b2e11945ae734e45fc5ec2bb0e5fb681dd15643b88cdc03d'
_PROGRAM = (0x10000093, 0x0000A103, 0x00208223, 0x0040A183,
            0x0040C203, 0x02402E23, 0x0E302E23, 0x0FC02283,
            0x0000006F)
_DATA = ((False, 0x100, 5, 0),
         (True, 0x104, 0x05050505, 1),
         (False, 0x104, 0xAABBCC05, 0),
         (False, 0x104, 0xAABBCC05, 0),
         (True, 0x3c, 5, 0xf),
         (True, 0xfc, 0xAABBCC05, 0xf),
         (False, 0xfc, 0xAABBCC05, 0))


def _sha(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise RuntimeError(f'PicoRV32 oracle input is not a regular file: {path}')
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_staged_pico(candidate: Path, validation_root: Path, *,
                         is_vhdl: bool, source_files: tuple[Path, ...],
                         candidate_sha256: str | None = None,
                         allow_pinned_loop_tail: bool = False) -> dict:
    if is_vhdl or len(source_files) != 1:
        raise ValueError('PicoRV32 direct oracle requires one SV source')
    candidate, source = Path(candidate), Path(source_files[0])
    if allow_pinned_loop_tail and candidate_sha256 != _PERF_OVERLAY_SHA:
        raise ValueError('loop-tail profile requires the pinned RV-Bench Pico overlay')
    tool = Path('/usr/bin/verilator')
    startup = Path(__file__).resolve().parents[2] / 'internal/soc_main.cpp'
    expected = ((source, _SOURCE_SHA), (candidate, candidate_sha256 or _CANDIDATE_SHA),
                (tool, _TOOL_SHA), (startup, _STARTUP_SHA))
    for path, digest in expected:
        if _sha(path) != digest:
            raise RuntimeError(f'PicoRV32 oracle input drift: {path}')
    available = next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()
                     if line.startswith('MemAvailable:'))
    if available < 12 * 1024 * 1024 or shutil.disk_usage(validation_root.parent).free < 4 * 1024**3:
        raise RuntimeError('PicoRV32 oracle resource preflight failed')
    validation_root.mkdir(mode=0o700)
    image = validation_root / 'masked.hex'
    words = list(_PROGRAM) + [0] * (0x100 // 4 - len(_PROGRAM)) + [5, 0xAABBCC00]
    image.write_text(''.join(f'{word:08x}\n' for word in words))
    if _sha(image) != _IMAGE_SHA:
        raise RuntimeError('PicoRV32 oracle program differs')
    verdict = hdl_process.validate_wrapper_simulation(
        'pico', [str(source)], [], wrapper_path=candidate,
        build_dir=validation_root, memory_file=image, simulation_cycles=500,
        timeout=120, validation_backing='single_shared')
    if (verdict.get('status'), verdict.get('stage'), verdict.get('smoke_only')) != (
            'pass', 'runtime', True):
        raise RuntimeError(f'PicoRV32 candidate simulation failed: {verdict.get("reason")}')
    executable = validation_root / 'build/Vverification_top'
    if not executable.is_file():
        raise RuntimeError('PicoRV32 validation executable is missing')
    argv = [str(executable), f'+MEMORY_HEX={image}']
    env = os.environ.copy()
    env.update(SIMULATION_CYCLES='500', TRACE_WB_EDGES='1')
    try:
        run = subprocess.run(argv, cwd=validation_root, env=env,
                             capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError('PicoRV32 response run timed out') from exc
    (validation_root / 'response.stdout').write_text(run.stdout)
    (validation_root / 'response.stderr').write_text(run.stderr)
    (validation_root / 'response.argv').write_text('\n'.join(argv) + '\n')
    if run.returncode != 0:
        raise RuntimeError('PicoRV32 response run failed: ' + run.stderr[-1200:])
    response = monitor(run.stdout)
    accepted = reconcile_accepted(run.stdout)
    observed = tuple((row.we, row.addr, row.wdata if row.we else row.rdata, row.sel)
                     for row in response.completions if row.addr in {0x100, 0x104, 0x3c, 0xfc})
    if (not masked_response_contract(response, accepted,
                                     allow_pinned_loop_tail=allow_pinned_loop_tail)
            or observed != _DATA):
        raise RuntimeError('PicoRV32 masked response or accepted-event contract differs')
    for path, digest in (*expected, (image, _IMAGE_SHA)):
        if _sha(path) != digest:
            raise RuntimeError(f'PicoRV32 oracle input changed after run: {path}')
    return {'status': 'pass', 'oracle': 'pico-masked-response-v1',
            'image_sha256': _IMAGE_SHA, 'response_run_argv': argv,
            'response': asdict(response), 'accepted': asdict(accepted),
            'observed_data': [list(row) for row in observed],
            'signature_smoke': verdict['status'],
            'allow_pinned_loop_tail': allow_pinned_loop_tail}


def masked_response_contract(response, accepted, *, allow_pinned_loop_tail: bool) -> bool:
    """Check the fixed program, with an opt-in tail of its sole self-loop read."""
    if response.status != 'pass' or accepted.status != 'pass':
        return False
    completions = response.completions
    if not allow_pinned_loop_tail:
        return (len(completions) == 50 and accepted.completion_count == 50
                and tuple((row.addr, row.rdata) for row in completions[:3]) ==
                ((0, _PROGRAM[0]), (4, _PROGRAM[1]), (8, _PROGRAM[2])))
    prefix = (
        (False, 0x00, _PROGRAM[0], 0), (False, 0x04, _PROGRAM[1], 0),
        (False, 0x08, _PROGRAM[2], 0), (False, 0x100, 5, 0),
        (False, 0x0c, _PROGRAM[3], 0), (True, 0x104, 0x05050505, 1),
        (False, 0x10, _PROGRAM[4], 0), (False, 0x104, 0xAABBCC05, 0),
        (False, 0x14, _PROGRAM[5], 0), (False, 0x104, 0xAABBCC05, 0),
        (False, 0x18, _PROGRAM[6], 0), (True, 0x3c, 5, 0xf),
        (False, 0x1c, _PROGRAM[7], 0), (True, 0xfc, 0xAABBCC05, 0xf),
        (False, 0x20, _PROGRAM[8], 0), (False, 0xfc, 0xAABBCC05, 0),
    )
    def row(event):
        return (event.we, event.addr,
                event.wdata if event.we else event.rdata, event.sel)
    return (len(completions) >= len(prefix) + 1
            and accepted.completion_count == len(completions)
            and tuple(map(row, completions[:len(prefix)])) == prefix
            and all(row(event) == (False, 0x20, _PROGRAM[8], 0)
                    for event in completions[len(prefix):]))

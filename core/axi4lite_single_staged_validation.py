"""Executable validation of pinned named AXI4-Lite Single SV/VHDL wrappers."""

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
_CORE_SHA256 = '206dc46b91fe3f517ad907518cace3755649b10fb52be9618bd811f05b6d531c'
_BENCH = _ROOT / 'core/fixtures/axi4lite_single_tb.sv'
_BENCH_SHA256 = '824312242f7f1b7686d1a7f4c45567b0eb3211ed7e3715e25ce54cf20b010295'
_ADAPTER = _ROOT / 'internal/axi4lite_to_wishbone.sv'
_ADAPTER_SHA256 = 'f239f2b687ba6e43b3d58a0581521e62a6bef857c34bd8d9ba0ebd6fcc837cca'
_CANDIDATE_SHA256 = 'c459118c48047c088f15505f98c86791454350e8844704e0fc43d94207447caf'
_TOOL = Path('/usr/bin/verilator')
_TOOL_SHA256 = 'd74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9'
_VHDL_CORE = _ROOT / 'core/fixtures/axi4lite_single_core.vhd'
_VHDL_CORE_SHA256 = 'fd886d65ea200816b18ac14ca2e2ea149cc12685351cda81e46cfb10bf51b62e'
_VHDL_BENCH = _ROOT / 'core/fixtures/axi4lite_single_tb.vhd'
_VHDL_BENCH_SHA256 = '8bdb724889e86396c26160cb7150b7552957cd36e674d7191ac7851c2ac04cb1'
_VHDL_ADAPTER = _ROOT / 'internal/axi4lite_to_wishbone.vhd'
_VHDL_ADAPTER_SHA256 = 'ca5e2a21208703d514f8ac23d8475e7b977d6aa03dd6ea9fe4605c9a1db3a3e9'
_VHDL_CANDIDATE_SHA256 = 'c903f84e7825339a064591dbb92e410e229ba1a4885b573955903d11e4eeb908'
_GHDL = Path('/usr/bin/ghdl')
_GHDL_SHA256 = '6e1c1ea01a4bb1238e146d81d1f45432e04e4bd265a495f95abab17143fe179d'
_PASS = re.compile(
    r'^PUBLIC_SV_OPTIN_READ_AFTER_WRITE_PASS aw=(\d+) w=(\d+) '
    r'write_wb=(\d+) write_ack=(\d+) b=(\d+) b_consume=(\d+) '
    r'ar=(\d+) read_wb=(\d+) read_ack=(\d+) r=(\d+) r_consume=(\d+) '
    r'held_b=(\d+) held_r=(\d+) state=112233d4$', re.MULTILINE)


def selected_memory_backing_receipt(is_vhdl: bool) -> dict[str, object]:
    """Facts checked by the exact same-address selected memory bench."""
    if type(is_vhdl) is not bool:
        raise ValueError('AXI4-Lite Single memory receipt language must be Boolean')
    return {
        'schema_version': 'selected-single-memory-backing/v1',
        'verified_harness_backing': 'single_shared',
        'source_sha256': _VHDL_CORE_SHA256 if is_vhdl else _CORE_SHA256,
        'bench_sha256': _VHDL_BENCH_SHA256 if is_vhdl else _BENCH_SHA256,
        'candidate_sha256': _VHDL_CANDIDATE_SHA256 if is_vhdl else _CANDIDATE_SHA256,
        'data_width_bits': 32,
        'address_unit': 'byte',
        'address_base_bytes': 0x1000,
        'capacity_bytes_per_instance': 1024,
        'selected_word_address_bytes': 0x1040,
        'alignment_bytes': 4,
        'write_mask': 'byte_select',
        'selected_write_select': 0xc if is_vhdl else 0x1,
        'initial_word': '11223344',
        'readback_word': '12343344' if is_vhdl else '112233d4',
        'memory_clock_edge': 'falling',
        'initial_reset_quiescence': True,
        'memory_reset': 'unknown',
        'cpu_physical_backing': 'unknown',
        'system_endianness': 'unknown',
        'startup_sequence': 'unknown',
    }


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
    source_files: tuple[Path, ...], candidate_sha256: str | None = None,
    adapter_path: Path | None = None, adapter_sha256: str | None = None,
) -> dict[str, object]:
    """Run the exact delayed-response write/read case against staged bytes.

    The public caller owns staging and promotion. The language selects one
    exact source/candidate/bench profile; neither can borrow the other.
    """
    if type(is_vhdl) is not bool:
        raise ValueError('AXI4-Lite Single staged validation language must be Boolean')
    if is_vhdl:
        return _validate_staged_vhdl(candidate, validation_root, source_files,
                                     candidate_sha256, adapter_path, adapter_sha256)
    if len(source_files) != 1:
        raise ValueError('AXI4-Lite Single staged validation requires exact selected source')
    adapter = Path(adapter_path) if adapter_path is not None else _ADAPTER
    pins = ((source_files[0], _CORE_SHA256), (_CORE, _CORE_SHA256), (_BENCH, _BENCH_SHA256),
            (adapter, adapter_sha256 or _ADAPTER_SHA256), (_TOOL, _TOOL_SHA256),
            (candidate, candidate_sha256 or _CANDIDATE_SHA256))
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
                    str(_BENCH), str(candidate), str(source_files[0]), str(adapter)]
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
    backing = selected_memory_backing_receipt(False)
    backing['candidate_sha256'] = candidate_sha256 or _CANDIDATE_SHA256
    return {'status': 'pass', 'result': matches[0].group(0),
            'machine_backing': backing,
            'compile_argv': compile_argv, 'run_argv': run_argv,
            'compile_time_rss': (validation_root / 'compile.time').read_text().strip(),
            'run_time_rss': (validation_root / 'run.time').read_text().strip(),
            'scratch_bytes': sum(p.stat().st_size for p in validation_root.rglob('*') if p.is_file())}


def _validate_staged_vhdl(candidate: Path, validation_root: Path,
                          source_files: tuple[Path, ...],
                          candidate_sha256: str | None = None,
                          adapter_path: Path | None = None,
                          adapter_sha256: str | None = None) -> dict[str, object]:
    if len(source_files) != 1:
        raise ValueError('AXI4-Lite Single VHDL staged validation requires exact selected source')
    adapter = Path(adapter_path) if adapter_path is not None else _VHDL_ADAPTER
    pins = ((source_files[0], _VHDL_CORE_SHA256), (_VHDL_CORE, _VHDL_CORE_SHA256),
            (_VHDL_BENCH, _VHDL_BENCH_SHA256), (adapter, adapter_sha256 or _VHDL_ADAPTER_SHA256),
            (_GHDL, _GHDL_SHA256), (candidate, candidate_sha256 or _VHDL_CANDIDATE_SHA256))
    for path, expected in pins:
        if _digest(path) != expected:
            raise RuntimeError(f'AXI4-Lite Single VHDL staged validation input drift: {path}')
    mem_kib = next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()
                   if line.startswith('MemAvailable:'))
    if mem_kib < 12 * 1024 * 1024 or shutil.disk_usage(validation_root.parent).free < 4 * 1024**3:
        raise RuntimeError('AXI4-Lite Single staged validation resource preflight failed')
    validation_root.mkdir(mode=0o700)
    steps = (
        ('analysis', [str(_GHDL), '-a', '--std=08', str(adapter),
                      str(source_files[0]), str(candidate), str(_VHDL_BENCH)], 90),
        ('elaboration', [str(_GHDL), '-e', '--std=08', 'tb'], 30),
        ('run', [str(_GHDL), '-r', '--std=08', 'tb', '--assert-level=error',
                 '--stop-time=290ns'], 10),
    )
    outputs = {}
    for name, argv, timeout in steps:
        result = _run(['/usr/bin/time', '-f', '%e %M', '-o',
                       str(validation_root / f'{name}.time'), *argv],
                      cwd=validation_root, timeout=timeout)
        (validation_root / f'{name}.argv').write_text('\n'.join(argv) + '\n')
        (validation_root / f'{name}.stdout').write_text(result.stdout)
        (validation_root / f'{name}.stderr').write_text(result.stderr)
        if result.returncode != 0:
            raise RuntimeError(f'AXI4-Lite Single VHDL staged {name} failed: '
                               + (result.stdout + result.stderr)[-1200:])
        outputs[name] = result.stdout + result.stderr
    run_text = outputs['run']
    if (run_text.count('PROCESSOR_AXI_DONE aw=1 w=1 b=1 ar=1 r=1') != 1 or
            run_text.count('GENERATED_VHDL_ACTIVE_PASS requests=2 acks=2') != 1):
        raise RuntimeError('AXI4-Lite Single VHDL staged response verdict missing or duplicated')
    for path, expected in pins:
        if _digest(path) != expected:
            raise RuntimeError(f'AXI4-Lite Single VHDL staged validation input drift after run: {path}')
    backing = selected_memory_backing_receipt(True)
    backing['candidate_sha256'] = candidate_sha256 or _VHDL_CANDIDATE_SHA256
    return {'status': 'pass', 'result': 'GENERATED_VHDL_ACTIVE_PASS requests=2 acks=2',
            'machine_backing': backing,
            'analysis_argv': steps[0][1], 'elaboration_argv': steps[1][1],
            'run_argv': steps[2][1],
            'analysis_time_rss': (validation_root / 'analysis.time').read_text().strip(),
            'elaboration_time_rss': (validation_root / 'elaboration.time').read_text().strip(),
            'run_time_rss': (validation_root / 'run.time').read_text().strip(),
            'scratch_bytes': sum(p.stat().st_size for p in validation_root.rglob('*') if p.is_file())}

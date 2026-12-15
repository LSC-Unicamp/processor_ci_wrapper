"""Current selected Pico wrapper: reset a delayed, still-pending read."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
from unittest import mock

import pytest

import main
from core import hdl_process
from core.wishbone_response_monitor import monitor, reconcile_accepted
from test_p1b_picorv32_public_generated_single import image_text
from test_p2b_public_typed_sv_direct import _pico_inputs


_CANDIDATE_SHA256 = 'ca6e1c13c2d981184f3708aaa09d7ccac533aec52c53c8b2621a212da86942b7'
_IMAGE_SHA256 = '3151d29731ebef8e61e850f6fc3c12b2f968c5189cd1528d09256fc1a0a3d8f7'
_SOC_MAIN_SHA256 = '335099464f72ea92b2e11945ae734e45fc5ec2bb0e5fb681dd15643b88cdc03d'


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _edges(stdout: str) -> list[tuple[int, int, int, int, int, int, int]]:
    rows = []
    for line in stdout.splitlines():
        if not line.startswith('WB_EDGE:core,'):
            continue
        parts = line.split(':', 1)[1].split(',')
        if len(parts) != 11:
            raise AssertionError(f'malformed selected WB edge: {line}')
        _, reset, cyc, stb, ack, we, address, _, _, _, cycle = parts
        rows.append((int(cycle), int(reset), int(cyc), int(stb),
                     int(ack), int(we), int(address, 16)))
    return rows


@pytest.mark.skipif(os.environ.get('P4B_PICO_PENDING_RESET') != '1',
                    reason='requires coordinated Wrapper HDL slot')
def test_selected_pico_pending_read_reset_and_fresh_progress(tmp_path: Path):
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) >= 12 * 1024 * 1024
    assert shutil.disk_usage(tmp_path).free >= 4 * 1024**3
    assert _sha(Path(hdl_process.INTERNAL_DIR) / 'soc_main.cpp') == _SOC_MAIN_SHA256

    config, source, selection, _, _ = _pico_inputs(tmp_path)
    image = tmp_path / 'masked.hex'
    image.write_text(image_text())
    assert _sha(image) == _IMAGE_SHA256
    output = tmp_path / 'output'
    # The previously certified public candidate is rendered from the same
    # selected source. This run has one lint and one full Verilator compile.
    main.build_wrapper(str(config), 'pico', 0, 'unused', str(source),
                       str(output), False, False, typed_sv_direct=selection)
    candidate = output / 'pico.sv'
    assert _sha(candidate) == _CANDIDATE_SHA256

    build = tmp_path / 'pending_build'
    calls = []
    original = hdl_process._run_capture

    def capture(argv, cwd, env=None, timeout=None):
        result = original(argv, cwd, env=env, timeout=timeout)
        calls.append((tuple(map(str, argv)), result.returncode,
                      result.stdout, result.stderr))
        return result

    with mock.patch.object(hdl_process, '_run_capture', side_effect=capture), \
         mock.patch.dict(os.environ, {'TRACE_WB_EDGES': '1', 'MAKEFLAGS': '-j1'}):
        verdict = hdl_process.validate_wrapper_simulation(
            'pico', [str(source / 'picorv32.v')], [],
            extra_flags=['-DWRAPPER_MEMORY_ACK_DELAY_CYCLES=5'],
            wrapper_path=candidate, config_path=config / 'pico.json',
            build_dir=build, memory_file=image, simulation_cycles=600,
            timeout=120, second_memory=False,
            validation_backing='single_shared',
        )
    assert verdict['status'] == 'pass', verdict
    assert len(calls) == 2 and all(call[1] == 0 for call in calls)
    assert '-DWRAPPER_MEMORY_ACK_DELAY_CYCLES=5' in calls[0][0]
    control = calls[1][2]
    (tmp_path / 'control.stdout').write_text(control)
    assert monitor(control).status == 'pass'
    assert reconcile_accepted(control).status == 'pass'
    pending = [row for row in _edges(control)
               if row[1:7] == (1, 1, 1, 0, 0, 0x104)]
    assert len(pending) >= 2, pending
    reset_cycle = pending[1][0]
    assert reset_cycle % 2 == 0

    executable = build / 'build' / 'Vverification_top'
    assert executable.is_file()
    reset_env = os.environ.copy()
    reset_env.update(TRACE_WB_EDGES='1', SIMULATION_CYCLES='600',
                     TEST_RESET_AT_CYCLE=str(reset_cycle),
                     TEST_RESET_RISING_EDGES='2')
    restarted = subprocess.run(
        [str(executable), f'+MEMORY_HEX={image.resolve()}'], cwd=build,
        env=reset_env, capture_output=True, text=True, timeout=120,
    )
    (tmp_path / 'reset.stdout').write_text(restarted.stdout)
    (tmp_path / 'reset.stderr').write_text(restarted.stderr)
    assert restarted.returncode == 0, restarted.stderr[-1200:]
    rows = _edges(restarted.stdout)
    reset_rows = [row for row in rows if row[0] in (reset_cycle, reset_cycle + 2)]
    assert len(reset_rows) == 2
    assert all(row[1] == 0 and row[4] == 0 for row in reset_rows)
    assert reset_rows[1][2:5] == (0, 0, 0)
    assert not any(line.startswith(('BUS:', 'ACCEPTED_EVENT:')) and
                   int(line.rsplit(',', 1)[1]) in (reset_cycle, reset_cycle + 2)
                   for line in restarted.stdout.splitlines())
    fresh = [row for row in rows
             if row[0] > reset_cycle + 2 and row[1:4] == (1, 1, 1)]
    assert fresh and fresh[0][6] == 0
    accepted = [line for line in restarted.stdout.splitlines()
                if line.startswith('ACCEPTED_EVENT:core,')]
    post_reset_accepted = [line for line in accepted
                           if int(line.rsplit(',', 1)[1]) > reset_cycle + 2]
    assert post_reset_accepted
    assert post_reset_accepted[0].startswith(
        'ACCEPTED_EVENT:core,R,0x00000000,')
    assert monitor(restarted.stdout).status == 'pass'
    assert reconcile_accepted(restarted.stdout).status == 'pass'
    assert 'END_OF_SIM,600' in restarted.stdout
    assert _sha(candidate) == _CANDIDATE_SHA256

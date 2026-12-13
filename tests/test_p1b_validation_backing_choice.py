"""Explicit 32-bit SV validation backing selection, not CPU storage inference."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
from pathlib import Path
from unittest import mock

import main
from core import hdl_process
from core.wishbone_response_monitor import monitor


ROOT = Path(__file__).resolve().parents[1]
SINGLE = ROOT / 'tests/fixtures/directed_workload/processorci_top.sv'
DUAL = ROOT / 'tests/fixtures/separate_memory/processorci_top.sv'


def test_backing_choice_roles_images_and_cli_fail_closed(tmp_path, monkeypatch, capsys):
    assert hashlib.sha256(SINGLE.read_bytes()).hexdigest() == (
        '0af290a5a53ffaab319a48b0ff6a0324e731f55be06f3a9431c1b42d4588c59a')
    assert hashlib.sha256(DUAL.read_bytes()).hexdigest() == (
        '5291b073d963be028a32f693f2bc2586f6a1022dbd2d1cd51612c53c1dff697e')
    hdl_process._require_sv_validation_backing_roles(SINGLE, False)
    hdl_process._require_sv_validation_backing_roles(DUAL, True)
    image = tmp_path / 'data.hex'
    image.write_text('@08\n11223344\n')
    for wrapper, second, image_arg, choice, reason in (
        (DUAL, False, None, 'single_shared', 'single_shared backing requires no DATA'),
        (SINGLE, True, image, 'dual_separate', 'validation backing requires output data_mem_cyc'),
        (DUAL, True, None, 'dual_separate', 'requires an explicit data_memory_file'),
        (DUAL, True, image, 'dual_shared', 'requires a real arbiter'),
    ):
        build = tmp_path / 'must_not_build'
        try:
            hdl_process.validate_wrapper_simulation(
                'fixture', [], [], wrapper_path=wrapper, build_dir=build,
                second_memory=second, data_memory_file=image_arg,
                validation_backing=choice)
        except ValueError as error:
            assert reason in str(error)
        else:
            raise AssertionError(f'unsupported backing {choice} admitted')
        assert not build.exists()

    forwarded = {}
    monkeypatch.setattr(main, 'validate_wrapper_simulation',
                        lambda **kw: forwarded.update(kw) or {'status': 'pass'})
    monkeypatch.setattr(sys, 'argv', ['main.py', '--validate', '-p', 'fixture',
                                    '--wrapper-path', str(DUAL), '--second-memory',
                                    '--data-memory-file', str(image),
                                    '--validation-backing', 'dual_separate'])
    try:
        main.main()
    except SystemExit as exc:
        assert exc.code == 0
    assert forwarded['validation_backing'] == 'dual_separate'
    assert forwarded['data_memory_file'] == str(image)
    assert json.loads(capsys.readouterr().out)['status'] == 'pass'


def test_real_same_address_shared_vs_separate_harness_control(tmp_path):
    available_kib = next(int(row.split()[1]) for row in
                         Path('/proc/meminfo').read_text().splitlines()
                         if row.startswith('MemAvailable:'))
    assert available_kib >= 12 * 1024 * 1024
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    core_image = tmp_path / 'core.hex'
    data_image = tmp_path / 'data.hex'
    core_image.write_text('@08\nA1B2C3D4\n')
    data_image.write_text('@08\n11223344\n')
    with mock.patch.dict(os.environ, {'TRACE_WB_EDGES': '1'}):
        shared = hdl_process.validate_wrapper_simulation(
            'single_shared', [], [], wrapper_path=SINGLE,
            build_dir=tmp_path / 'single', second_memory=False,
            memory_file=core_image, simulation_cycles=35,
            validation_backing='single_shared')
        separate = hdl_process.validate_wrapper_simulation(
            'dual_separate', [], [], wrapper_path=DUAL,
            build_dir=tmp_path / 'dual', second_memory=True,
            memory_file=core_image, data_memory_file=data_image,
            simulation_cycles=35, validation_backing='dual_separate')
    assert shared['status'] == separate['status'] == 'pass', (shared, separate)
    shared_events = monitor(shared['stdout_tail']).completions
    separate_events = monitor(separate['stdout_tail']).completions
    assert any(e.port == 'core' and e.we and e.addr == 0x20 and
               e.wdata == 0xA1B2C3D4 for e in shared_events)
    assert any(e.port == 'core' and not e.we and e.addr == 0x20 and
               e.rdata == 0xA1B2C3D4 for e in shared_events)
    assert {(e.port, e.rdata) for e in separate_events
            if not e.we and e.addr == 0x20} == {
                ('core', 0xA1B2C3D4), ('data_mem', 0x11223344)}

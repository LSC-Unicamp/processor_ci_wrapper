"""Explicit 32-bit SV validation backing selection, not CPU storage inference."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from dataclasses import FrozenInstanceError
from pathlib import Path
from unittest import mock

import main
from core import hdl_process
from core.wishbone_response_monitor import monitor


ROOT = Path(__file__).resolve().parents[1]
SINGLE = ROOT / 'tests/fixtures/directed_workload/processorci_top.sv'
DUAL = ROOT / 'tests/fixtures/separate_memory/processorci_top.sv'
VHDL_SINGLE = ROOT / 'tests/fixtures/vhdl_response_parity/processorci_top.vhd'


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


def test_explicit_backing_returns_pinned_machine_profile_only(tmp_path, monkeypatch):
    data_image = tmp_path / 'data.hex'
    data_image.write_text('@08\n11223344\n')
    monkeypatch.setattr(hdl_process, '_run_capture', lambda *args, **kwargs:
                        subprocess.CompletedProcess(args[0], 1, '', 'stopped before HDL'))

    selected = (
        (SINGLE, False, None, 'single_shared', (('core', 'unified'),)),
        (DUAL, True, data_image, 'dual_separate',
         (('core', 'instruction'), ('data_mem', 'data'))),
    )
    for wrapper, second, image, backing, roles in selected:
        result = hdl_process.validate_wrapper_simulation(
            'fixture', [], [], wrapper_path=wrapper,
            build_dir=tmp_path / backing, second_memory=second,
            data_memory_file=image, validation_backing=backing)
        assert result['status'] == 'compile_error'
        profile = result['validation_machine_profile']
        assert profile['schema_version'] == 'validation-harness-machine-profile/v1'
        assert profile['external_roles'] == roles
        assert profile['validation_backing'] == backing
        assert profile['cpu_physical_backing'] == 'unknown'
        assert profile['data_width_bits'] == 32
        assert (profile['address_unit'], profile['address_base_bytes'],
                profile['backing_word_bytes'], profile['capacity_bytes_per_instance']) == (
                    'byte', 0, 4, 4096)
        assert profile['write_mask'] == 'byte_select'
        assert profile['strict_address_checks'] is False
        assert profile['system_endianness'] == 'unknown'
        assert profile['memory_clock_edge'] == 'rising'
        assert profile['wrapper_reset_wire'] == 'rst_n'
        assert profile['memory_reset'] == 'unknown'
        assert profile['startup_sequence'] == 'unknown'
        assert len(profile['harness_source_sha256']) == 2

    default = hdl_process.validate_wrapper_simulation(
        'fixture', [], [], wrapper_path=SINGLE, build_dir=tmp_path / 'default')
    assert default['status'] == 'compile_error'
    assert 'validation_machine_profile' not in default

    vhdl = hdl_process.validate_wrapper_simulation(
        'fixture', [], [], wrapper_path=VHDL_SINGLE,
        build_dir=tmp_path / 'vhdl', is_vhdl=True,
        validation_backing='single_shared')
    assert vhdl['status'] == 'compile_error'
    assert vhdl['validation_machine_profile']['language'] == 'vhdl'
    assert vhdl['validation_machine_profile']['write_mask'] == 'full_word'
    assert vhdl['validation_machine_profile']['cpu_physical_backing'] == 'unknown'

    frozen = hdl_process._validation_harness_machine_profile(
        'dual_separate', is_vhdl=True, vhdl_memory_byte_select=True,
        sv_dual_bundled_sink_contract=False)
    assert frozen.language == 'vhdl'
    assert frozen.write_mask == 'byte_select'
    assert frozen.cpu_physical_backing == 'unknown'
    assert frozen.memory_reset == 'none'
    bundled = hdl_process._validation_harness_machine_profile(
        'dual_separate', is_vhdl=False, vhdl_memory_byte_select=False,
        sv_dual_bundled_sink_contract=True)
    assert bundled.memory_reset == 'active_low_pending_cancel'
    try:
        frozen.cpu_physical_backing = 'dual_separate'
    except FrozenInstanceError:
        pass
    else:
        raise AssertionError('validation machine profile was mutable')


def test_explicit_backing_rejects_harness_source_drift_before_build(tmp_path, monkeypatch):
    source_root = tmp_path / 'source'
    source_root.mkdir()
    for name, _ in hdl_process._VALIDATION_HARNESS_SHA256['sv']:
        (source_root / name).write_bytes((Path(hdl_process.INTERNAL_DIR) / name).read_bytes())
    (source_root / 'memory.sv').write_bytes(
        (source_root / 'memory.sv').read_bytes() + b'\n// drift\n')
    monkeypatch.setattr(hdl_process, 'INTERNAL_DIR', str(source_root))
    build = tmp_path / 'must_not_build'
    try:
        hdl_process.validate_wrapper_simulation(
            'fixture', [], [], wrapper_path=SINGLE, build_dir=build,
            validation_backing='single_shared')
    except ValueError as error:
        assert 'validation backing harness source changed: memory.sv' in str(error)
    else:
        raise AssertionError('drifted harness source admitted')
    assert not build.exists()

    for flag in ('-DENABLE_SECOND_MEMORY', '-DRVBENCH_DATA_MEM_WIDTH=64',
                 '+define+ENABLE_SECOND_MEMORY', '-fhidden.args'):
        blocked = tmp_path / 'blocked'
        try:
            hdl_process.validate_wrapper_simulation(
                'fixture', [], [], extra_flags=[flag], wrapper_path=SINGLE,
                build_dir=blocked, validation_backing='single_shared')
        except ValueError as error:
            assert 'validation backing' in str(error)
        else:
            raise AssertionError(f'harness control flag admitted: {flag}')
        assert not blocked.exists()


def test_explicit_backing_rejects_high_instruction_memory_injection(tmp_path):
    original = SINGLE.read_text()
    marker = '    input  logic        core_ack\n);'
    assert original.count(marker) == 1
    wrapper = tmp_path / 'high_memory.sv'
    wrapper.write_text(original.replace(
        marker, '    input  logic        core_ack,\n'
                '    input logic [31:0] core_data_in_hi\n);', 1))
    assert hdl_process._HIGH_INSTRUCTION_MEMORY_PORT.search(wrapper.read_text())
    build = tmp_path / 'must_not_build'
    try:
        hdl_process.validate_wrapper_simulation(
            'fixture', [], [], wrapper_path=wrapper, build_dir=build,
            validation_backing='single_shared')
    except ValueError as error:
        assert 'validation backing cannot admit extra HighInstructionMemory' in str(error)
    else:
        raise AssertionError('third harness memory admitted as single_shared')
    assert not build.exists()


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

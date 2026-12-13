"""Finite 64-bit DATA port-width admission before validator build work."""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path
from unittest import mock

from core import hdl_process


ROOT = Path(__file__).resolve().parents[1]
WIDE = ROOT / 'tests/fixtures/separate_memory_64bit/processorci_top.sv'
NARROW = ROOT / 'tests/fixtures/separate_memory/processorci_top.sv'
NEORV32 = ROOT / 'tests/fixtures/p4c_neorv32_selected_wrapper.vhd'


def test_pinned_64bit_data_ports_admitted_and_32bit_rejected(tmp_path):
    assert hashlib.sha256(WIDE.read_bytes()).hexdigest() == (
        '44207bbfa1038bbf92c7bdc0ea350c9e879258d42778081366f288aa140aa285')
    hdl_process._require_sv_64bit_data_wrapper(WIDE)
    invalid = tmp_path / 'narrow.sv'
    invalid.write_bytes(NARROW.read_bytes())
    build = tmp_path / 'must_not_build'
    try:
        hdl_process.validate_wrapper_simulation(
            'narrow', [], [], wrapper_path=invalid, build_dir=build,
            second_memory=True, data_memory_width=64)
    except ValueError as error:
        assert '64-bit DATA requires output data_mem_sel[7:0]' in str(error)
    else:
        raise AssertionError('32-bit DATA wrapper admitted to 64-bit sink')
    assert not build.exists()
    assert hashlib.sha256(NEORV32.read_bytes()).hexdigest() == (
        '64493e3971552f754a24c9d9334aef64a1d9127ef711342af9586e7f1d5fcc1c')
    try:
        hdl_process.validate_wrapper_simulation(
            'neorv32', [], [], wrapper_path=NEORV32,
            build_dir=build, is_vhdl=True, second_memory=True,
            data_memory_width=64)
    except ValueError as error:
        assert 'VHDL validation supports only data_memory_width=32' in str(error)
    else:
        raise AssertionError('32-bit NEORV32 wrapper admitted to 64-bit VHDL sink')
    assert not build.exists()

    for old, new in (
        ('output logic [7:0] data_mem_sel', 'output logic [3:0] data_mem_sel'),
        ('output logic [63:0] data_mem_data_out',
         'output logic [31:0] data_mem_data_out'),
        ('input logic [63:0] data_mem_data_in',
         'input logic [31:0] data_mem_data_in'),
    ):
        changed = tmp_path / 'changed.sv'
        changed.write_text(WIDE.read_text().replace(old, new))
        assert changed.read_text() != WIDE.read_text()
        try:
            hdl_process._require_sv_64bit_data_wrapper(changed)
        except ValueError as error:
            assert '64-bit DATA requires' in str(error)
        else:
            raise AssertionError('mutated DATA width admitted')


def test_existing_32bit_validation_does_not_select_width_guard(tmp_path):
    with mock.patch.object(hdl_process, '_require_sv_64bit_data_wrapper',
                           side_effect=AssertionError('64-bit guard used')) as guard, \
         mock.patch.object(hdl_process, '_run_capture',
                           return_value=subprocess.CompletedProcess([], 1, '', 'compile stopped')):
        result = hdl_process.validate_wrapper_simulation(
            'narrow', [], [], wrapper_path=NARROW, build_dir=tmp_path / 'build',
            second_memory=True, data_memory_width=32)
    guard.assert_not_called()
    assert result['status'] == 'compile_error'


def test_supported_widths_keep_selection_and_larger_widths_reject_before_build(tmp_path):
    for width in (96, 128):
        build = tmp_path / f'rejected-{width}'
        try:
            hdl_process.validate_wrapper_simulation(
                'wide', [], [], wrapper_path=WIDE, build_dir=build,
                second_memory=True, data_memory_width=width)
        except ValueError as error:
            assert 'supports only data_memory_width=32 or 64' in str(error)
        else:
            raise AssertionError(f'{width}-bit SV DATA profile was admitted')
        assert not build.exists()

    with mock.patch.object(hdl_process, '_run_capture',
                           return_value=subprocess.CompletedProcess([], 1, '', 'compile stopped')) as run:
        default = hdl_process.validate_wrapper_simulation(
            'narrow', [], [], wrapper_path=NARROW,
            build_dir=tmp_path / 'default', second_memory=True)
        explicit32 = hdl_process.validate_wrapper_simulation(
            'narrow', [], [], wrapper_path=NARROW,
            build_dir=tmp_path / 'explicit32', second_memory=True,
            data_memory_width=32)
        wide = hdl_process.validate_wrapper_simulation(
            'wide', [], [], wrapper_path=WIDE,
            build_dir=tmp_path / 'explicit64', second_memory=True,
            data_memory_width=64)
    assert [default['status'], explicit32['status'], wide['status']] == [
        'compile_error'] * 3
    commands = [call.args[0] for call in run.call_args_list]
    assert len(commands) == 3
    assert commands[0].count('-DRVBENCH_DATA_MEM_WIDTH=32') == 1
    assert commands[1].count('-DRVBENCH_DATA_MEM_WIDTH=32') == 1
    assert commands[2].count('-DRVBENCH_DATA_MEM_WIDTH=64') == 1

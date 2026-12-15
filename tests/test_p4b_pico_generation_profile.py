"""Pure admission and public dispatch checks for the selected Pico P4-B receipt."""

from __future__ import annotations

from dataclasses import FrozenInstanceError, asdict
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

import main
from core.hdl_process import _validation_harness_machine_profile
from core.p4b_generation_profile import (PICO_SINGLE, VEX_DUAL,
                                         admit_pico_single_profile,
                                         admit_single_adapter_profile,
                                         selected_single_profile_id)
from test_p2b_public_typed_sv_direct import _pico_inputs
from test_p2c_vex_public_promotion import SELECTION as VEX_SELECTION


PICO_SHA = '0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622'


def _harness() -> dict:
    return asdict(_validation_harness_machine_profile(
        'single_shared', is_vhdl=False, vhdl_memory_byte_select=False,
        sv_dual_bundled_sink_contract=False))


def test_pico_receipt_pins_selected_startup_and_rejects_unproved_requests():
    inputs = dict(profile_id=PICO_SINGLE, source_sha256=PICO_SHA,
                  config_sha256='a' * 64, plan_sha256='b' * 64,
                  candidate_sha256='c' * 64, harness=_harness())
    receipt = admit_pico_single_profile(**inputs)
    projection = receipt.projection()
    assert projection['schema_version'] == 'p4b-generation-machine-profile/v1'
    assert projection['source_sha256'] == PICO_SHA
    assert projection['candidate_sha256'] == 'c' * 64
    assert projection['verified_harness_backing'] == 'single_shared'
    assert projection['cpu_physical_backing'] == 'unknown'
    assert projection['endpoint_data_bits'] == projection['backing_data_bits'] == 32
    assert projection['width_conversion'] == 'identity'
    assert projection['system_endianness'] == 'little'
    assert projection['cpu_reset_polarity'] == 'active_high'
    assert projection['memory_reset'] == 'none'
    assert projection['clock_enable'] == 'direct_sys_clk_no_enable'
    assert projection['startup_sequence'] == 'rst_n_low_5_rising_edges_then_release'
    assert projection['harness_source_sha256'][-1] == (
        'soc_main.cpp', '335099464f72ea92b2e11945ae734e45fc5ec2bb0e5fb681dd15643b88cdc03d')
    with pytest.raises(FrozenInstanceError):
        receipt.cpu_physical_backing = 'shared'
    for changed in (
        {'profile_id': 'pico64-single-harness-v1'},
        {'source_sha256': '0' * 64},
        {'candidate_sha256': 'not-a-digest'},
        {'harness': {**_harness(), 'cpu_physical_backing': 'shared'}},
        {'harness': {**_harness(), 'data_width_bits': 64}},
    ):
        with pytest.raises(ValueError, match='P4-B'):
            admit_pico_single_profile(**(inputs | changed))


def test_public_pico_opt_in_routes_and_unsupported_route_rejects_before_staging(tmp_path):
    selection = SimpleNamespace()
    call = dict(config=str(tmp_path / 'missing-config'), processor='pico', context=0,
                model='unused', processor_path=str(tmp_path / 'missing-source'),
                output=str(tmp_path / 'output'), convert=False, format=False,
                typed_sv_direct=selection, typed_sv_direct_validate=True)
    with mock.patch.object(main, '_build_typed_sv_direct_wrapper',
                           return_value={'profile_id': PICO_SINGLE}) as build:
        assert main.build_wrapper(**call, p4b_profile=PICO_SINGLE) == {
            'profile_id': PICO_SINGLE}
    assert build.call_args.kwargs['p4b_profile'] == PICO_SINGLE
    with pytest.raises(ValueError, match='P4-B requested profile'):
        main.build_wrapper(**(call | {'typed_sv_direct': None,
                                    'typed_sv_direct_validate': False}),
                           p4b_profile=PICO_SINGLE)
    assert not (tmp_path / 'output').exists()


def test_public_pico_candidate_receipt_and_missing_harness_preserve_known_good(tmp_path):
    config, source_root, selection, _, _ = _pico_inputs(tmp_path)
    source = source_root / 'picorv32.v'
    output = tmp_path / 'output'
    output.mkdir()
    known_good = output / 'pico.sv'
    known_good.write_text('known good\n')
    observed = SimpleNamespace(source_hashes=((str(source), PICO_SHA),))
    checked = SimpleNamespace(instance='selected instance', assignments='',
                              declarations='')
    verdict = {'status': 'pass', 'stage': 'runtime', 'signature_found': True,
               'validation_machine_profile': _harness()}
    seen = []

    def render_candidate(*args, **kwargs):
        staging = args[4]
        candidate = Path(staging) / 'pico.sv'
        candidate.write_text('selected candidate\n')

    def validate(*args, **kwargs):
        seen.append(kwargs)
        return verdict

    call = dict(config=str(config), processor='pico', context=0, model='unused',
                processor_path=str(source_root), output=str(output), convert=False,
                format=False, typed_sv_direct=selection,
                typed_sv_direct_validate=True)
    with mock.patch.object(main, 'observe_sv_top', return_value=observed), \
         mock.patch.object(main, 'admit_typed_wishbone_single',
                           return_value=SimpleNamespace(status='admitted')), \
         mock.patch.object(main, 'render_checked_sv_instance', return_value=checked), \
         mock.patch.object(main, 'generate_wrapper', side_effect=render_candidate), \
         mock.patch.object(main.subprocess, 'run',
                           return_value=subprocess.CompletedProcess([], 0, '', '')), \
         mock.patch.object(main, 'validate_wrapper_simulation', side_effect=validate):
        profile = main.build_wrapper(**call, p4b_profile=PICO_SINGLE)
        assert profile['candidate_sha256'] == hashlib.sha256(
            b'selected candidate\n').hexdigest()
        assert profile['verified_harness_backing'] == 'single_shared'
        assert seen[-1]['validation_backing'] == 'single_shared'
        assert known_good.read_text() == 'selected candidate\n'

        known_good.write_text('known good again\n')
        verdict.pop('validation_machine_profile')
        with pytest.raises(ValueError, match='P4-B selected Single validation harness'):
            main.build_wrapper(**call, p4b_profile=PICO_SINGLE)
        assert known_good.read_text() == 'known good again\n'

        assert main.build_wrapper(**call) is None
        assert 'validation_backing' not in seen[-1]
        assert known_good.read_text() == 'selected candidate\n'


def test_cli_opt_in_emits_only_selected_profile(tmp_path, monkeypatch, capsys):
    received = {}
    monkeypatch.setattr(main, 'build_wrapper',
                        lambda **kwargs: received.update(kwargs) or
                        {'schema_version': 'p4b-generation-machine-profile/v1'})
    monkeypatch.setattr(sys, 'argv', [
        'main.py', '-p', 'pico', '-P', str(tmp_path),
        '--p4b-profile', PICO_SINGLE,
    ])
    main.main()
    assert received['p4b_profile'] == PICO_SINGLE
    assert json.loads(capsys.readouterr().out) == {
        'schema_version': 'p4b-generation-machine-profile/v1'}


def test_public_vex_source_bound_receipt_proves_split_harness_only(tmp_path):
    from core import vexriscv_dual_admission as pin
    from core import vexriscv_dual_staged_validation as staged

    output = tmp_path / 'output'
    output.mkdir()
    known = output / 'VexRiscv.sv'
    known.write_text('known good\n')
    call = dict(config=str(pin._CONFIG.parent), processor='VexRiscv',
                context=0, model='unused', processor_path=str(pin._CHECKOUT),
                output=str(output), convert=False, format=False,
                vexriscv_dual_simulation=VEX_SELECTION,
                vexriscv_dual_validate=True)
    with mock.patch.object(staged, 'validate_staged_vexriscv_dual',
                           return_value={
                               'status': 'pass',
                               'split_image': 'VEX_PUBLIC_SPLIT_IMAGE_PASS '
                                              'addr=80000000 instruction=800000b7 '
                                              'data=12345678',
                           }) as validate:
        profile = main.build_wrapper(**call, p4b_profile=VEX_DUAL)
        assert validate.call_count == 1
    assert profile['candidate_sha256'] == staged._CANDIDATE_SHA256
    assert profile['source_sha256'] == pin._SOURCE_SHA256
    assert profile['external_roles'] == (('core', 'instruction'), ('data_mem', 'data'))
    assert profile['verified_harness_backing'] == 'dual_separate'
    assert profile['cpu_physical_backing'] == 'unknown'
    assert profile['endpoint_address_unit'] == 'byte'
    assert profile['endpoint_alignment'] == 'word_shift_4_byte_aligned'
    assert profile['system_endianness'] == 'little'
    assert profile['harness_address_base_bytes'] == 'role_specific'
    assert profile['endpoint_address_base'] == 'no_base_offset'
    assert profile['memory_clock_edge'] == 'falling'
    assert profile['harness_write_mask'] == 'selected_byte_lane_1'
    assert profile['memory_reset'] == 'initial_reset_images_retained'
    assert profile['clock_enable'] == 'direct_clk_no_enable'
    assert profile['startup_sequence'] == 'reset_high_8_rising_edges_then_release'
    assert hashlib.sha256(known.read_bytes()).hexdigest() == staged._CANDIDATE_SHA256

    known.write_text('known good again\n')
    with mock.patch.object(staged, 'validate_staged_vexriscv_dual',
                           return_value={'status': 'pass'}):
        with pytest.raises(ValueError, match='P4-B Vex selected source'):
            main.build_wrapper(**call, p4b_profile=VEX_DUAL)
    assert known.read_text() == 'known good again\n'
    with mock.patch.object(staged, 'validate_staged_vexriscv_dual',
                           return_value={'status': 'failed'}):
        with pytest.raises(ValueError, match='P4-B Vex selected source'):
            main.build_wrapper(**call, p4b_profile=VEX_DUAL)
    assert known.read_text() == 'known good again\n'
    with pytest.raises(ValueError, match='P4-B Vex profile'):
        main.build_wrapper(**call, p4b_profile='vex64-dual-v1')


@pytest.mark.parametrize('family,is_vhdl', [
    ('ahb_single', False), ('ahb_single', True),
    ('axi4lite_single', False), ('axi4lite_single', True),
    ('simple_axi4_single', False), ('simple_axi4_single', True),
])
def test_six_single_receipts_pin_selected_source_candidate_and_backing(
        family, is_vhdl):
    if family == 'ahb_single':
        from core.ahb_single_staged_validation import _PINS
        source, candidate = _PINS[is_vhdl]['source'], _PINS[is_vhdl]['candidate']
    elif family == 'axi4lite_single':
        from core import axi4lite_single_staged_validation as staged
        source, candidate = ((staged._VHDL_CORE_SHA256, staged._VHDL_CANDIDATE_SHA256)
                             if is_vhdl else (staged._CORE_SHA256, staged._CANDIDATE_SHA256))
    else:
        from core.simple_axi4_single_staged_validation import _FIXTURES
        source, candidate = _FIXTURES[is_vhdl]['source'], _FIXTURES[is_vhdl]['candidate']
    name = selected_single_profile_id(family, is_vhdl)
    staged_verdict = {'status': 'pass'}
    if family == 'ahb_single':
        staged_verdict['result'] = _PINS[is_vhdl]['marker']
    elif family == 'axi4lite_single':
        staged_verdict['machine_backing'] = staged.selected_memory_backing_receipt(is_vhdl)
    else:
        staged_verdict['result'] = _FIXTURES[is_vhdl]['backing_result']
        assert _FIXTURES[is_vhdl]['marker'].fullmatch(staged_verdict['result'])
    inputs = dict(profile_id=name, family=family, is_vhdl=is_vhdl,
                  source_sha256=source, config_sha256='a' * 64,
                  candidate_sha256=candidate, staged_verdict=staged_verdict)
    receipt = admit_single_adapter_profile(**inputs)
    assert receipt.profile_id == name
    assert receipt.source_sha256 == source
    assert receipt.candidate_sha256 == candidate
    assert receipt.external_roles == (('core', 'unified'),)
    assert receipt.verified_harness_backing == 'single_shared'
    if family == 'axi4lite_single':
        assert receipt.harness_address_base_bytes == 0x1000
        assert receipt.harness_write_mask == 'byte_select'
        assert receipt.memory_clock_edge == 'falling'
        with pytest.raises(ValueError, match='memory backing verdict'):
            admit_single_adapter_profile(**(inputs | {
                'staged_verdict': {'status': 'pass'},
            }))
    else:
        assert receipt.harness_address_base_bytes == 0x1040
        assert receipt.memory_clock_edge == (
            'rising' if family == 'ahb_single' else 'falling')
        for bad_verdict in ({'status': 'pass'},
                            {'status': 'pass', 'result': 'OTHER_PASS'}):
            with pytest.raises(ValueError, match='memory backing marker'):
                admit_single_adapter_profile(**(inputs | {
                    'staged_verdict': bad_verdict,
                }))
    assert receipt.cpu_physical_backing == 'unknown'
    assert receipt.system_endianness == 'little'
    assert receipt.cpu_reset_polarity == 'active_low'
    assert receipt.memory_reset == 'none'
    assert receipt.clock_enable == 'direct_sys_clk_no_enable'
    expected_startup = {
        ('ahb_single', False): 'rst_n_low_2_rising_edges_then_release',
        ('ahb_single', True): 'rst_n_low_1_rising_edge_release_at_12ns',
        ('axi4lite_single', False): 'rst_n_low_3_rising_edges_then_release',
        ('axi4lite_single', True): 'rst_n_low_1_rising_edge_release_at_12ns',
        ('simple_axi4_single', False): 'rst_n_low_2_rising_edges_then_release',
        ('simple_axi4_single', True): 'rst_n_low_1_rising_edge_release_at_12ns',
    }
    assert receipt.startup_sequence == expected_startup[family, is_vhdl]
    with pytest.raises(ValueError, match='P4-B'):
        admit_single_adapter_profile(**(inputs | {'profile_id': name.replace('32', '64')}))
    with pytest.raises(ValueError, match='P4-B'):
        admit_single_adapter_profile(**(inputs | {'candidate_sha256': '0' * 64}))
    with pytest.raises(ValueError, match='P4-B'):
        admit_single_adapter_profile(**(inputs | {'staged_verdict': {'status': 'failed'}}))


def test_selected_simple_missing_or_wrong_backing_marker_preserves_output(tmp_path):
    from test_p4a_simple_sv_public_accepted import CHANNELS, source_core

    source_dir, config_dir, output = (tmp_path / name for name in
                                      ('source', 'config', 'output'))
    source_dir.mkdir()
    config_dir.mkdir()
    output.mkdir()
    selected = source_dir / 'core.sv'
    selected.write_text(source_core())
    (config_dir / 'fixture.json').write_text(json.dumps({
        'files': [selected.name], 'top_module': 'fixture_core',
        'interface': {
            'bus_type': 'AXI', 'memory_interface': 'Single',
            'accepted_handshake_opt_in': True,
            'axi4_capability_profile': 'simple32-id4-onebeat-okay-v1',
        },
        'connections': {f'AXI_{name}': f'AXI_{name}' for name in CHANNELS},
    }))
    known_good = output / 'fixture.sv'
    known_good.write_text('known good\n')
    call = dict(config=str(config_dir), processor='fixture', context=10,
                model='unused', processor_path=str(source_dir),
                output=str(output), convert=False, format=False,
                require_selected_p2b_binding=True, selected_adapter_validate=True,
                p4b_profile=selected_single_profile_id('simple_axi4_single', False))
    for verdict in ({'status': 'pass'},
                    {'status': 'pass', 'result': 'OTHER_PASS'}):
        with mock.patch('core.simple_axi4_selected_observation.observe_selected_simple_axi4',
                        return_value=SimpleNamespace(status='admitted')), \
             mock.patch.object(main, 'process_verilog',
                               return_value=(selected.read_text(), [], [], [str(selected)])), \
             mock.patch('core.simple_axi4_single_staged_validation.validate_staged_simple_axi4_single',
                        return_value=verdict), \
             pytest.raises(ValueError, match='P4-B simple AXI4 selected memory backing marker'):
            main.build_wrapper(**call)
        assert known_good.read_text() == 'known good\n'
        assert not list(tmp_path.glob('.wrapper-candidate-*'))


def test_selected_single_authored_machine_assumptions_reject_before_staging(tmp_path):
    from core.simple_axi4_single_staged_validation import _FIXTURES
    from test_p4a_simple_sv_public_accepted import CHANNELS, source_core

    source_dir, config_dir, output = (tmp_path / name for name in
                                      ('source', 'config', 'output'))
    source_dir.mkdir()
    config_dir.mkdir()
    output.mkdir()
    selected = source_dir / 'core.sv'
    selected.write_text(source_core())
    config_file = config_dir / 'fixture.json'
    authored = {
        'files': [selected.name], 'top_module': 'fixture_core',
        'interface': {
            'bus_type': 'AXI', 'memory_interface': 'Single',
            'accepted_handshake_opt_in': True,
            'axi4_capability_profile': 'simple32-id4-onebeat-okay-v1',
        },
        'connections': {f'AXI_{name}': f'AXI_{name}' for name in CHANNELS},
    }
    known_good = output / 'fixture.sv'
    known_good.write_text('known good\n')
    call = dict(config=str(config_dir), processor='fixture', context=10,
                model='unused', processor_path=str(source_dir),
                output=str(output), convert=False, format=False,
                require_selected_p2b_binding=True, selected_adapter_validate=True,
                p4b_profile=selected_single_profile_id('simple_axi4_single', False))
    for key, value in (('memory_backing', 'dual_separate'),
                       ('endianness', 'big'), ('byte_order', 'big'),
                       ('unaligned', True)):
        rejection = ('axi4_capability_profile conflicts with authored capability unaligned'
                     if key == 'unaligned' else
                     'P4-B unsupported authored machine assumption')
        authored['interface'][key] = value
        config_file.write_text(json.dumps(authored))
        with mock.patch('core.simple_axi4_selected_observation.observe_selected_simple_axi4',
                        return_value=SimpleNamespace(status='admitted')), \
             mock.patch.object(main, 'process_verilog',
                               return_value=(selected.read_text(), [], [], [str(selected)])), \
             mock.patch('core.simple_axi4_single_staged_validation.validate_staged_simple_axi4_single',
                        return_value={'status': 'pass',
                                      'result': _FIXTURES[False]['backing_result']}) as validate, \
             pytest.raises(ValueError, match=rejection):
            main.build_wrapper(**call)
        validate.assert_not_called()
        assert known_good.read_text() == 'known good\n'
        authored['interface'].pop(key)

    # Omitted P4-B selection retains the prior compatibility behavior.
    authored['interface']['memory_backing'] = 'dual_separate'
    config_file.write_text(json.dumps(authored))
    with mock.patch('core.simple_axi4_selected_observation.observe_selected_simple_axi4',
                    return_value=SimpleNamespace(status='admitted')), \
         mock.patch.object(main, 'process_verilog',
                           return_value=(selected.read_text(), [], [], [str(selected)])), \
         mock.patch('core.simple_axi4_single_staged_validation.validate_staged_simple_axi4_single',
                    return_value={'status': 'pass',
                                  'result': _FIXTURES[False]['backing_result']}):
        assert main.build_wrapper(**(call | {'p4b_profile': None})) is None
    assert known_good.read_text() != 'known good\n'

    authored['interface'].pop('memory_backing')
    config_file.write_text(json.dumps(authored))
    with mock.patch('core.simple_axi4_selected_observation.observe_selected_simple_axi4',
                    return_value=SimpleNamespace(status='admitted')), \
         mock.patch.object(main, 'process_verilog',
                           return_value=(selected.read_text(), [], [], [str(selected)])), \
         mock.patch('core.simple_axi4_single_staged_validation.validate_staged_simple_axi4_single',
                    return_value={'status': 'pass',
                                  'result': _FIXTURES[False]['backing_result']}):
        profile = main.build_wrapper(**call)
    assert profile['verified_harness_backing'] == 'single_shared'
    assert profile['cpu_physical_backing'] == 'unknown'

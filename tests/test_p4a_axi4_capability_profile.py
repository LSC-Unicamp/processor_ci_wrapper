"""Public preflight boundary for the selected simple AXI4 capability."""

import json
from pathlib import Path
from unittest import mock

import pytest

import main


PROFILE = 'simple32-id4-onebeat-okay-v1'


def config(*, vhdl=False, dual=False, selection=True, profile=PROFILE):
    interface = {'bus_type': 'AXI',
                 'memory_interface': 'Dual' if dual else 'Single'}
    if selection is not None:
        interface['accepted_handshake_opt_in'] = selection
    if profile is not None:
        interface['axi4_capability_profile'] = profile
    return {'files': ['core.vhd' if vhdl else 'core.sv'],
            'top_module': 'core', 'interface': interface}


@pytest.mark.parametrize('vhdl,dual', (
    (False, False), (False, True), (True, False), (True, True)))
def test_exact_profile_selects_all_four_generated_shapes(vhdl, dual):
    assert main._preflight_accepted_handshake_opt_in(
        config(vhdl=vhdl, dual=dual), False, True) is True


@pytest.mark.parametrize('selection,profile', (
    (None, PROFILE), (False, PROFILE), (True, None), (True, ''),
    (True, 'full-axi4'), (True, 1), (True, True),
))
def test_profile_is_required_only_for_exact_true_selection(selection, profile):
    with pytest.raises(ValueError, match='axi4_capability_profile'):
        main._preflight_accepted_handshake_opt_in(
            config(selection=selection, profile=profile), False, True)
    if selection is not True:
        without_profile = config(selection=selection, profile=None)
        assert main._preflight_accepted_handshake_opt_in(
            without_profile, False, True) is False


@pytest.mark.parametrize('capability,value', (
    ('data_width', 64), ('address_width', 64), ('id_width', 8),
    ('axi_data_width', 64),
    ('burst_length', 4), ('AWLEN', 3), ('supports_burst', True),
    ('WLAST', True), ('supports_last', True),
    ('error_response', True), ('supports_error', True),
    ('unaligned', True),
    ('axi4_extra_channels', True),
))
def test_explicit_extra_capabilities_fail_closed(capability, value):
    authored = config()
    authored['interface'][capability] = value
    with pytest.raises(ValueError, match='conflicts with authored capability'):
        main._preflight_accepted_handshake_opt_in(authored, False, True)


@pytest.mark.parametrize('mutate,reason', (
    (lambda c: c.update(axi4_capability_profile=PROFILE), 'selected interface'),
    (lambda c: c.update(interface_sv={'axi4_capability_profile': PROFILE}),
     'unselected interface'),
    (lambda c: c['interface'].update(bus_type='AHB'), 'requires SV or VHDL AXI'),
    (lambda c: c['interface'].update(memory_interface='None'), 'requires SV or VHDL AXI'),
))
def test_wrong_location_or_interface_rejects(mutate, reason):
    authored = config(vhdl=True)
    mutate(authored)
    with pytest.raises(ValueError, match=reason):
        main._preflight_accepted_handshake_opt_in(authored, False, True)


def test_override_and_non_generated_routes_reject():
    authored = config()
    with pytest.raises(ValueError, match='without HDL override'):
        main._preflight_accepted_handshake_opt_in(authored, True, True)
    with pytest.raises(ValueError, match='overlay or typed'):
        main._preflight_accepted_handshake_opt_in(authored, False, False)


@pytest.mark.parametrize('vhdl,dual', (
    (False, False), (False, True), (True, False), (True, True)))
@pytest.mark.parametrize('bad', ('missing', 'wrong', 'burst', 'unaligned'))
def test_public_route_rejects_before_staging(tmp_path: Path, vhdl, dual, bad):
    source = tmp_path / 'source'
    config_dir = tmp_path / 'config'
    output = tmp_path / 'new' / 'output'
    source.mkdir()
    config_dir.mkdir()
    authored = config(vhdl=vhdl, dual=dual)
    if bad == 'missing':
        del authored['interface']['axi4_capability_profile']
    elif bad == 'wrong':
        authored['interface']['axi4_capability_profile'] = 'full-axi4'
    elif bad == 'burst':
        authored['interface']['burst_length'] = 4
    else:
        authored['interface']['unaligned'] = True
    (config_dir / 'fixture.json').write_text(json.dumps(authored))
    with mock.patch.object(main, 'process_verilog') as sv, \
         mock.patch.object(main, 'process_vhdl') as vhdl_process, \
         mock.patch.object(main, 'selected_input_hashes') as hashes:
        with pytest.raises(ValueError, match=(
                'conflicts with authored capability unaligned'
                if bad == 'unaligned' else 'axi4_capability_profile')):
            main.build_wrapper(str(config_dir), 'fixture', 10, 'unused',
                               str(source), str(output), False, False)
    assert not output.parent.exists()
    sv.assert_not_called()
    vhdl_process.assert_not_called()
    hashes.assert_not_called()

"""Finite public AXI4-Lite selected-profile preflight; old opt-in stays compatible."""

import pytest
import hashlib
from unittest import mock

from main import _preflight_decoupled_write_opt_in
from core.observed_protocol import SelectedInterfaceAdmission
from test_p4a_axi4lite_public_sv_core_optin import _reject, _run


PROFILE = 'lite32-serial-okay-cancel-v1'


def config(value=True, *, profile=PROFILE, memory='Single'):
    interface = {'bus_type': 'AXI-Lite', 'memory_interface': memory,
                 'decoupled_write_opt_in': value}
    if profile is not None:
        interface['axi4lite_capability_profile'] = profile
    return {'interface': interface, 'files': ['core.sv']}


def test_exact_selected_profile_and_legacy_selection():
    for memory in ('Single', 'Dual'):
        assert _preflight_decoupled_write_opt_in(config(memory=memory), False, True)
        vhdl = config(memory=memory)
        vhdl['files'] = ['core.vhd']
        assert _preflight_decoupled_write_opt_in(vhdl, False, True)
        # Old explicit true remains selectable but is not a qualified profile.
        assert _preflight_decoupled_write_opt_in(
            config(memory=memory, profile=None), False, True)
    assert not _preflight_decoupled_write_opt_in(config(False, profile=None), False, True)
    assert not _preflight_decoupled_write_opt_in(
        {'interface': {'bus_type': 'AXI-Lite', 'memory_interface': 'Single'}}, False, True)


@pytest.mark.parametrize('bad,reason', [
    ({'axi4lite_capability_profile': PROFILE}, 'inside the selected interface'),
    (config(False), 'requires decoupled_write_opt_in=true'),
    (config(profile='full-axi4lite'), 'requires exact'),
    (config(profile=1), 'requires exact'),
    (config() | {'interface_sv': {'bus_type': 'AXI-Lite', 'memory_interface': 'Single'}},
     'unselected interface'),
    (config() | {'interface': {'bus_type': 'AXI-Lite', 'memory_interface': 'Single',
                              'axi4lite_capability_profile': PROFILE}},
     'requires decoupled_write_opt_in=true'),
])
def test_profile_rejects_misplacement_and_wrong_selection(bad, reason):
    with pytest.raises(ValueError, match=reason):
        _preflight_decoupled_write_opt_in(bad, False, True)


def test_vhdl_rejects_profile_in_unselected_sv_interface():
    selected = config()
    selected['files'] = ['core.vhd']
    selected['interface_sv'] = {'axi4lite_capability_profile': PROFILE}
    with pytest.raises(ValueError, match='unselected interface_sv'):
        _preflight_decoupled_write_opt_in(selected, False, True)


@pytest.mark.parametrize('capability', [
    'beats', 'awlen', 'arlen', 'wlast', 'rlast', 'data_width', 'addr_width',
    'id_width', 'max_outstanding', 'w_before_aw', 'read_write_overlap',
    'uncanceled_late_ack', 'unaligned', 'error_response',
])
def test_profile_rejects_authored_unsupported_capability(capability):
    selected = config()
    selected['interface'][capability] = True
    with pytest.raises(ValueError, match='conflicts with authored capability'):
        _preflight_decoupled_write_opt_in(selected, False, True)


def test_unprofiled_true_rejects_conflicting_capability_before_staging(tmp_path):
    for capability in ('beats', 'uncanceled_late_ack', 'DATA_WIDTH'):
        selected = config(profile=None)['interface']
        selected[capability] = True
        with pytest.raises(ValueError, match=f'conflicts with authored capability {capability}'):
            _preflight_decoupled_write_opt_in({'interface': selected, 'files': ['core.sv']},
                                              False, True)
    _reject(tmp_path, selected, match='conflicts with authored capability')


def test_profile_rejects_unselected_routes_before_generation():
    with pytest.raises(ValueError, match='unsupported for overlay or typed'):
        _preflight_decoupled_write_opt_in(config(), False, False)
    for bus, memory in [('AXI', 'Single'), ('AHB', 'Single'),
                        ('AXI-Lite', 'Triple')]:
        selected = config()
        selected['interface']['bus_type'] = bus
        selected['interface']['memory_interface'] = memory
        with pytest.raises(ValueError, match='requires AXI-Lite Single or Dual'):
            _preflight_decoupled_write_opt_in(selected, False, True)


def test_public_route_profile_selects_guard_and_preserves_unprofiled_bytes(tmp_path):
    old = _run(tmp_path / 'old', {
        'bus_type': 'AXI-Lite', 'memory_interface': 'Single',
        'decoupled_write_opt_in': True,
    })
    # This byte-comparison fixture has a one-port mocked core. The separate
    # selected-top test observes a complete 21-port core with real tools.
    with mock.patch('core.axi4lite_selected_observation.observe_selected_axi4lite_single',
                    return_value=SelectedInterfaceAdmission(
                        'admitted', 'byte-comparison control', 'axi4-lite', None)), \
            mock.patch('core.axi_sv_scalar_receipt.admit_named_sv_scalar'):
        profiled = _run(tmp_path / 'profiled', config()['interface'])
    assert hashlib.sha256(old).hexdigest() == 'b8ab7219ae3d9253dd134050d2f1580bf66da311ad2c9112f8dbeb5f42b16518'
    assert b'SINGLE_ALIGNED_ADDR_GUARD' not in old
    assert profiled.count(b'.SINGLE_ALIGNED_ADDR_GUARD (1)') == 1
    assert old != profiled
    assert profiled.count(b'.DECOUPLED_WRITE_OPT_IN (1)') == 1


def test_public_route_rejects_conflicting_profile_before_staging(tmp_path):
    selected = config()['interface']
    selected['uncanceled_late_ack'] = True
    _reject(tmp_path, selected, match='conflicts with authored capability')

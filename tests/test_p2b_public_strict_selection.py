"""Public strict P2-B selection preserves legacy behavior by default."""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

import main
from test_p4a_axi4lite_public_sv_core_optin_read_after_write import CORE as LITE_CORE, CHANNELS as LITE_CHANNELS
from test_p4a_simple_sv_public_accepted import CHANNELS, source_core
from test_p4a_axi4lite_public_sv_core_optin import _reject

LITE_SOURCE_SHA256 = '91b93fdb5018f2a8f49e4f115bce17e554ff4b62d5620e941f1be66959434368'
LITE_CONFIG_SHA256 = '3663436322a9ffdaa2748f8f52f326506ba874c2fcecb678957ed03fec7d3f2f'
LITE_CANDIDATE_SHA256 = 'c459118c48047c088f15505f98c86791454350e8844704e0fc43d94207447caf'


@pytest.mark.parametrize('interface', [
    {'bus_type': 'AXI-Lite', 'memory_interface': 'Single',
     'decoupled_write_opt_in': True},
    {'bus_type': 'AXI-Lite', 'memory_interface': 'Single'},
    {'bus_type': 'AXI', 'memory_interface': 'Single',
     'accepted_handshake_opt_in': False},
])
def test_strict_rejects_compatibility_before_staging(tmp_path, interface):
    _reject(tmp_path, interface, flags={'require_selected_p2b_binding': True},
            match='requires an admitted named')


@pytest.mark.parametrize('family', ['lite', 'simple'])
def test_strict_named_selection_keeps_source_and_generated_receipts(tmp_path: Path, family):
    lite = family == 'lite'
    source_text = LITE_CORE if lite else source_core()
    names = LITE_CHANNELS if lite else tuple(f'AXI_{name}' for name in CHANNELS)
    interface = ({'bus_type': 'AXI-Lite', 'memory_interface': 'Single',
                  'decoupled_write_opt_in': True,
                  'axi4lite_capability_profile': 'lite32-serial-okay-cancel-v1'}
                 if lite else
                 {'bus_type': 'AXI', 'memory_interface': 'Single',
                  'accepted_handshake_opt_in': True,
                  'axi4_capability_profile': 'simple32-id4-onebeat-okay-v1'})
    source, config, output = (tmp_path / part for part in ('source', 'config', 'output'))
    source.mkdir()
    config.mkdir()
    selected = source / 'core.sv'
    selected.write_text(source_text)
    (config / 'fixture.json').write_text(json.dumps({
        'files': [selected.name], 'top_module': 'fixture_core',
        'interface': interface, 'connections': {name: name for name in names},
    }))
    observer_name = ('core.axi4lite_selected_observation.observe_selected_axi4lite_single'
                     if lite else
                     'core.simple_axi4_selected_observation.observe_selected_simple_axi4')
    receipt_name = ('core.axi4lite_sv_adapter_receipt.admit_named_axi4lite_sv_adapter'
                    if lite else
                    'core.simple_axi4_sv_adapter_receipt.admit_named_simple_axi4_sv_adapter')
    receipt_module = __import__(receipt_name.rsplit('.', 1)[0], fromlist=[''])
    receipt = getattr(receipt_module, receipt_name.rsplit('.', 1)[1])
    from core.axi_sv_scalar_receipt import admit_named_sv_scalar
    receipts = []

    def checked_receipt(*args, **kwargs):
        result = receipt(*args, **kwargs)
        receipts.append(result)
        return result

    with mock.patch(observer_name, return_value=SimpleNamespace(status='admitted')) as observer, \
         mock.patch.object(main, 'process_verilog', return_value=(
             source_text, [], [], [str(selected)])), \
         mock.patch('core.axi_sv_scalar_receipt.admit_named_sv_scalar',
                    wraps=admit_named_sv_scalar) as scalar_check, \
         mock.patch(receipt_name, side_effect=checked_receipt) as receipt_check, \
         mock.patch.object(main, 'simulate_to_check') as validator:
        main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                           str(output), False, False,
                           require_selected_p2b_binding=True)
    observer.assert_called_once()
    scalar_check.assert_called_once()
    receipt_check.assert_called_once()
    validator.assert_called_once()
    candidate = output / 'fixture.sv'
    assert candidate.is_file()
    assert receipts[0].wrapper_sha256 == hashlib.sha256(candidate.read_bytes()).hexdigest()
    if lite:
        assert hashlib.sha256(selected.read_bytes()).hexdigest() == LITE_SOURCE_SHA256
        assert hashlib.sha256((config / 'fixture.json').read_bytes()).hexdigest() == LITE_CONFIG_SHA256
        assert receipts[0].wrapper_sha256 == LITE_CANDIDATE_SHA256


def test_cli_flag_is_generation_only(monkeypatch):
    monkeypatch.setattr('sys.argv', [
        'main.py', '-p', 'fixture', '-P', 'source', '--require-selected-p2b-binding',
    ])
    with mock.patch.object(main, 'build_wrapper') as build:
        main.main()
    assert build.call_args.kwargs['require_selected_p2b_binding'] is True
    monkeypatch.setattr('sys.argv', [
        'main.py', '-p', 'fixture', '--validate', '--require-selected-p2b-binding',
    ])
    with pytest.raises(SystemExit, match='2'):
        main.main()

"""Pure generated SV scalar controls; top observation is mocked."""

from pathlib import Path
import re
from types import SimpleNamespace
from unittest import mock

import pytest

import main
from core.axi_sv_scalar_receipt import admit_named_sv_scalar
from test_p1a_axi4lite_public_single_reset import render as lite_single
from test_p4a_axi4lite_public_sv_dual_optin import _render as lite_dual
from test_p4a_axi4lite_public_sv_core_optin import _run as unprofiled_lite
from test_p4a_simple_sv_public_accepted import render as simple_single
from test_p4a_simple_sv_dual_public_accepted import render as simple_dual


def _observers():
    admitted = SimpleNamespace(status='admitted')
    names = (
        'core.axi4lite_selected_observation.observe_selected_axi4lite_single',
        'core.axi4lite_dual_selected_observation.observe_selected_axi4lite_dual',
        'core.simple_axi4_selected_observation.observe_selected_simple_axi4',
        'core.simple_axi4_dual_selected_observation.observe_selected_simple_axi4_dual',
    )
    return [mock.patch(name, return_value=admitted) for name in names]


def _render(root: Path, family: str, dual: bool) -> Path:
    if family == 'axi4lite' and not dual:
        return lite_single(root)[2]
    if family == 'axi4lite':
        lite_dual(root, {'bus_type': 'AXI-Lite', 'memory_interface': 'Dual',
                         'decoupled_write_opt_in': True,
                         'axi4lite_capability_profile': 'lite32-serial-okay-cancel-v1'})
        return root / 'output/fixture.sv'
    if not dual:
        return simple_single(root, True)[1]
    return simple_dual(root, True)[1]


@pytest.mark.parametrize(('family', 'dual'), (
    ('axi4lite', False), ('axi4lite', True),
    ('simple_axi4', False), ('simple_axi4', True),
))
def test_named_selected_scalar_edges(tmp_path: Path, family: str, dual: bool):
    patches = _observers()
    with patches[0], patches[1], patches[2], patches[3]:
        wrapper = _render(tmp_path, family, dual)
    receipt = admit_named_sv_scalar(wrapper, family=family, dual=dual)
    assert len(receipt.edges) == (6 if dual else 4)
    assert ('Processor', 'rst_ni', '~rst_core') in receipt.edges


@pytest.mark.parametrize(('family', 'dual', 'instance', 'port'), (
    ('axi4lite', False, 'Processor', 'rst_ni'),
    ('simple_axi4', True, 'u_data_axi4_to_wishbone_simple', 'rst_n'),
))
def test_selected_reset_mutation_rejects_before_validation(
    tmp_path: Path, family: str, dual: bool, instance: str, port: str,
):
    original = main.generate_wrapper

    def changed(*args, **kwargs):
        original(*args, **kwargs)
        output = Path(args[4]) / 'fixture.sv'
        text = output.read_text()
        start = text.index(instance + ' (')
        end = text.index(');', start) + 2
        block, count = re.subn(
            rf'(\.{port}\s*\()~rst_core(\))',
            r'\g<1>rst_core\g<2>', text[start:end], count=1)
        assert count == 1
        output.write_text(text[:start] + block + text[end:])

    patches = _observers()
    with patches[0], patches[1], patches[2], patches[3], \
         mock.patch.object(main, 'generate_wrapper', side_effect=changed), \
         pytest.raises(ValueError, match='clock/reset edge differs'):
        _render(tmp_path, family, dual)


def test_unprofiled_and_omitted_routes_bypass(tmp_path: Path):
    with mock.patch('core.axi_sv_scalar_receipt.admit_named_sv_scalar',
                    side_effect=AssertionError('selected-only receipt called')):
        unprofiled_lite(tmp_path / 'unprofiled', {
            'bus_type': 'AXI-Lite', 'memory_interface': 'Single',
            'decoupled_write_opt_in': True,
        })
        simple_single(tmp_path / 'omitted', None)
        simple_single(tmp_path / 'false', False)

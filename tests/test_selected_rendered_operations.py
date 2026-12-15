"""Shared rendered port association checks for selected AXI profiles."""

import importlib
import re

import pytest

from core.make_wrapper import (
    AXI4_CORE_FEEDBACK_WIDTHS, AXI4_SV_FORWARD_WIDTHS,
    AXI4_VHDL_SIMPLE_FORWARD_WIDTHS, AXI4LITE_CORE_FEEDBACK_WIDTHS,
    AXI4LITE_FORWARD_WIDTHS, generate_instance, generate_instance_vhdl,
)
from core.typed_operation_plan import OperationError
from test_named_endpoint_admission import SIMPLE_DUAL_MAP, SIMPLE_DUAL_SV_CORE
from test_p4a_axi4lite_generated_sv_core_smoke import CORE as LITE_SV_CORE
from test_p4a_axi4lite_generated_vhdl_core_smoke import CORE as LITE_VHDL_CORE, PORTS
from test_p4a_simple_sv_public_accepted import CHANNELS as SIMPLE_CHANNELS, source_core
from test_p4a_simple_sv_dual_public_accepted import CORE_CHANNELS
from test_p4a_simple_vhdl_public_accepted import _core as simple_vhdl_core
from test_p4a_simple_vhdl_dual_public_accepted import _core as simple_vhdl_dual_core


def _profiles():
    lite_names = (*AXI4LITE_FORWARD_WIDTHS, *AXI4LITE_CORE_FEEDBACK_WIDTHS)
    single_names = tuple('AXI_' + name for name in SIMPLE_CHANNELS)
    dual_names = (tuple('AXI_' + name for name in CORE_CHANNELS) +
                  tuple('DATA_AXI_' + name for name in CORE_CHANNELS))
    return {
        'lite_sv': ('core.axi4lite_sv_core_operations',
                    'admit_selected_axi4lite_sv_core_operations',
                    LITE_SV_CORE, {n: n for n in lite_names}, False,
                    {'use_adapter': True, 'axi4lite_core_feedback': True},
                    AXI4LITE_FORWARD_WIDTHS, AXI4LITE_CORE_FEEDBACK_WIDTHS,
                    ('AWADDR', 'AWREADY', 'RDATA')),
        'lite_vhdl': ('core.axi4lite_vhdl_core_operations',
                      'admit_selected_axi4lite_vhdl_core_operations',
                      LITE_VHDL_CORE, {n: n for n in PORTS}, True,
                      {'use_adapter': True, 'axi4lite_core_feedback': True},
                      AXI4LITE_FORWARD_WIDTHS, AXI4LITE_CORE_FEEDBACK_WIDTHS,
                      ('AWADDR', 'AWREADY', 'RDATA')),
        'simple_sv_single': ('core.simple_axi4_sv_single_operations',
                             'admit_selected_simple_axi4_sv_single_operations',
                             source_core(), {n: n for n in single_names}, False,
                             {'use_adapter': True, 'axi4_core_feedback': True},
                             AXI4_SV_FORWARD_WIDTHS, AXI4_CORE_FEEDBACK_WIDTHS,
                             ('AXI_AWADDR', 'AXI_WREADY', 'AXI_RDATA')),
        'simple_vhdl_single': ('core.simple_axi4_vhdl_single_operations',
                               'admit_selected_simple_axi4_vhdl_single_operations',
                               simple_vhdl_core(), {n: n for n in single_names}, True,
                               {'use_adapter': True, 'axi4_core_feedback': True},
                               AXI4_VHDL_SIMPLE_FORWARD_WIDTHS, AXI4_CORE_FEEDBACK_WIDTHS,
                               ('AXI_AWADDR', 'AXI_WREADY', 'AXI_RDATA')),
        'simple_sv_dual': ('core.simple_axi4_sv_dual_operations',
                           'admit_named_simple_axi4_sv_dual_operations',
                           SIMPLE_DUAL_SV_CORE, SIMPLE_DUAL_MAP, False,
                           {'use_adapter': True, 'second_memory': True,
                            'axi4_core_feedback': True, 'simple_axi4_dual_complete': True},
                           AXI4_SV_FORWARD_WIDTHS, AXI4_CORE_FEEDBACK_WIDTHS,
                           ('AXI_AWADDR', 'DATA_AXI_WREADY', 'DATA_AXI_RDATA')),
        'simple_vhdl_dual': ('core.simple_axi4_vhdl_dual_operations',
                             'admit_selected_simple_axi4_vhdl_dual_operations',
                             simple_vhdl_dual_core(), {n: n for n in dual_names}, True,
                             {'use_adapter': True, 'second_memory': True,
                              'axi4_core_feedback': True, 'simple_axi4_dual_complete': True},
                             AXI4_VHDL_SIMPLE_FORWARD_WIDTHS, AXI4_CORE_FEEDBACK_WIDTHS,
                             ('AXI_AWADDR', 'DATA_AXI_AWREADY', 'DATA_AXI_RDATA')),
    }


@pytest.mark.parametrize('profile', _profiles())
def test_selected_edges_and_mutations(profile):
    module, hook, source, mapping, vhdl, options, forward, feedback, signals = _profiles()[profile]
    render = generate_instance_vhdl if vhdl else generate_instance
    admit = getattr(importlib.import_module(module), hook)
    instance, *_ = render(source, mapping.copy(), **options)
    admit(instance, forward, feedback)
    for signal in signals:
        if vhdl:
            pattern = rf'(?m)^(\s*{signal}\s*=>\s*){signal}\b'
            replacement = lambda match: match[1] + ('open' if signal.endswith('RDATA')
                                                       else "'0'")
        else:
            pattern = rf'(\.{signal}\s*\()[^)]*(\))'
            replacement = lambda match: match[1] + ('' if signal.endswith('RDATA')
                                                      else "1'b0") + match[2]
        changed, count = re.subn(pattern, replacement, instance, count=1)
        assert count == 1, (profile, signal)
        with pytest.raises(OperationError):
            admit(changed, forward, feedback)


@pytest.mark.parametrize('profile', _profiles())
def test_selected_hook_and_compatibility_route(monkeypatch, profile):
    module, hook, source, mapping, vhdl, options, _, _, _ = _profiles()[profile]
    render = generate_instance_vhdl if vhdl else generate_instance
    operations = importlib.import_module(module)

    def reject(*_args):
        raise OperationError('rendered operation rejected')

    monkeypatch.setattr(operations, hook, reject)
    with pytest.raises(OperationError, match='rendered operation rejected'):
        render(source, mapping.copy(), **options)
    compatible = options.copy()
    compatible.pop('axi4lite_core_feedback', None)
    compatible.pop('axi4_core_feedback', None)
    compatible.pop('simple_axi4_dual_complete', None)
    render(source, mapping.copy(), **compatible)


@pytest.mark.parametrize('profile,old,new,expected', [
    ('lite_vhdl', 'AWREADY : in std_logic;', 'awready : IN std_logic;',
     'awready => AWREADY'),
    ('simple_vhdl_single', 'AXI_AWREADY : in std_logic;',
     'axi_awready : IN std_logic;', 'axi_awready => AXI_AWREADY'),
    ('simple_vhdl_dual', 'DATA_AXI_AWREADY : in std_logic;',
     'data_axi_awready : IN std_logic;', 'data_axi_awready => DATA_AXI_AWREADY'),
])
def test_vhdl_casefolded_selected_port(profile, old, new, expected):
    module, hook, source, mapping, _, options, forward, feedback, _ = _profiles()[profile]
    changed = source.replace(old, new, 1)
    assert changed != source
    instance, *_ = generate_instance_vhdl(changed, mapping.copy(), **options)
    assert expected in instance
    getattr(importlib.import_module(module), hook)(instance, forward, feedback)


@pytest.mark.parametrize('profile', ['simple_sv_dual', 'simple_vhdl_dual'])
def test_dual_roles_reject_cross_connections_and_missing_ports(profile):
    module, hook, source, mapping, vhdl, options, forward, feedback, _ = _profiles()[profile]
    render = generate_instance_vhdl if vhdl else generate_instance
    admit = getattr(importlib.import_module(module), hook)
    instance, *_ = render(source, mapping.copy(), **options)
    signal = 'DATA_AXI_AWREADY'
    if vhdl:
        changed, count = re.subn(r'(?m)^(\s*DATA_AXI_AWREADY\s*=>\s*)DATA_AXI_AWREADY\b',
                                 lambda match: match[1] + 'AXI_AWREADY', instance, count=1)
        missing, removed = re.subn(r'(?m)^\s*DATA_AXI_RVALID\s*=>[^\n]*\n',
                                   '', instance, count=1)
    else:
        changed, count = re.subn(r'(\.DATA_AXI_AWREADY\s*\()[^)]*(\))',
                                 lambda match: match[1] + 'AXI_AWREADY' + match[2],
                                 instance, count=1)
        missing, removed = re.subn(r'(?m)^\s*\.DATA_AXI_RVALID\s*\([^\n]*\n',
                                   '', instance, count=1)
    assert count == removed == 1
    for mutant in (changed, missing):
        with pytest.raises(OperationError):
            admit(mutant, forward, feedback)

"""Pure controls for selected AHB tool observation admission."""

import hashlib
import json
from pathlib import Path
from unittest import mock

import pytest

import main
from core.ahb_selected_observation import (
    admit_ahb_single_observation, observe_selected_ahb_single,
)
from core.interface_plan import InterfaceSpec, PortSpec
from core.make_wrapper import AHB_SINGLE_PORTS
from core.observed_protocol import SelectedInterfaceAdmission
from core.verilator_port_evidence import PortEvidence
from core.ghdl_port_evidence import PortEvidence as VhdlPortEvidence


PROFILE = 'ahb32-nonseq-single-okay-v1'


def _evidence(source: Path) -> PortEvidence:
    ports = tuple(PortSpec(name, direction, width, 'other')
                  for name, (direction, width) in AHB_SINGLE_PORTS.items())
    return PortEvidence(
        'ok', 'test selected-top observation',
        InterfaceSpec('interface-spec/v1', 'unclassified', ports),
        ('verilator', '--top-module', 'fixture_core', str(source)),
        ((str(source), hashlib.sha256(source.read_bytes()).hexdigest()),),
        (),
    )


def test_exact_observed_ahb_ports_protocol_and_topology_fail_closed(tmp_path):
    source = tmp_path / 'core.sv'
    source.write_text('module fixture_core; endmodule\n')
    config = {'files': ['core.sv'], 'top_module': 'fixture_core', 'two_memory': False}
    observed = _evidence(source)
    with mock.patch('core.ahb_selected_observation.observe_sv_top', return_value=observed):
        admitted = observe_selected_ahb_single(config, tmp_path, is_vhdl=False)
    assert admitted.status == 'admitted' and admitted.protocol == 'ahb-lite'
    assert admitted.topology.status == 'observed_unified_role'
    assert admitted.topology.legacy_role_disagreement is False
    assert admitted.topology.physical_storage == 'unknown'
    assert admit_ahb_single_observation(observed, legacy_two_memory=True).status == 'unsupported'
    source.write_text(source.read_text() + '// changed\n')
    assert admit_ahb_single_observation(observed, legacy_two_memory=False).status == 'unsupported'


def test_public_selected_rejects_observation_before_render_but_false_skips(tmp_path):
    config = tmp_path / 'config'
    config.mkdir()
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'core.sv').write_text('module fixture_core; endmodule\n')
    selected = {
        'files': ['core.sv'], 'top_module': 'fixture_core',
        'interface': {'bus_type': 'AHB', 'memory_interface': 'Single',
                      'ahb_single_opt_in': True, 'ahb_capability_profile': PROFILE},
    }
    (config / 'fixture.json').write_text(json.dumps(selected))
    rejected = SelectedInterfaceAdmission('unsupported', 'changed observation', None, None)
    with mock.patch('core.ahb_selected_observation.observe_selected_ahb_single',
                    return_value=rejected) as observe, \
            mock.patch.object(main, '_build_wrapper', side_effect=AssertionError('render reached')):
        with pytest.raises(ValueError, match='changed observation'):
            main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                               str(tmp_path / 'output'), False, False)
    observe.assert_called_once()
    selected['interface']['ahb_single_opt_in'] = False
    selected['interface'].pop('ahb_capability_profile')
    assert main._preflight_ahb_single_opt_in(selected, False, True) is False


def test_ghdl_lowercase_selected_ports_keep_exact_ahb_profile(tmp_path):
    source = tmp_path / 'core.vhd'
    source.write_text('entity fixture_core is end;\n')
    ports = tuple(PortSpec(name.casefold(), direction, width, 'other')
                  for name, (direction, width) in AHB_SINGLE_PORTS.items())
    path = str(source)
    observed = VhdlPortEvidence(
        'ok', 'GHDL original/synthesized port agreement',
        InterfaceSpec('interface-spec/v1', 'unclassified', ports),
        (('ghdl', 'file-to-xml', path),), (path,),
        ((path, hashlib.sha256(source.read_bytes()).hexdigest()),),
    )
    admitted = admit_ahb_single_observation(observed, legacy_two_memory=False)
    assert admitted.status == 'admitted'
    assert admitted.topology.observation_kind == 'ghdl_xml_synth_json'
    assert 'haddr' in dict(admitted.topology.port_names_by_role)['unified']
    changed = tuple(PortSpec(port.name, port.direction,
                             16 if port.name == 'haddr' else port.width,
                             port.role) for port in ports)
    changed_observed = VhdlPortEvidence(
        'ok', 'changed', InterfaceSpec('interface-spec/v1', 'unclassified', changed),
        observed.argv, observed.sources, observed.source_hashes,
    )
    assert admit_ahb_single_observation(changed_observed,
                                       legacy_two_memory=False).status == 'unsupported'

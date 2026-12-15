"""Selected interface evidence, parameter, topology, and role boundaries."""

import hashlib
import json
import subprocess
from dataclasses import replace
from pathlib import Path
from unittest import mock

import pytest

import main
from core.ahb_selected_observation import admit_ahb_single_observation, observe_selected_ahb_single
from core.axi4lite_selected_observation import _EXPECTED as AXI4LITE_SINGLE, admit_axi4lite_single_observation
from core.axi4lite_dual_selected_observation import _EXPECTED as AXI4LITE_DUAL, admit_axi4lite_dual_observation
from core.axi4lite_dual_selected_observation import _EXPECTED as _LITE
from core.ghdl_port_evidence import PortEvidence as VhdlPortEvidence, observe_vhdl_top
from core.interface_plan import InterfaceSpec, PortSpec
from core.interface_topology import TopologyEvidence, assess_tool_observed_roles
from core.make_wrapper import AHB_SINGLE_PORTS
from core.named_axi_dual_role_scope import assess_named_axi_dual_role_scope
from core.observed_protocol import SelectedInterfaceAdmission
from core.simple_axi4_selected_observation import _EXPECTED as SIMPLE_SINGLE, admit_selected_simple_axi4
from core.simple_axi4_dual_selected_observation import _EXPECTED as SIMPLE_DUAL, admit_selected_simple_axi4_dual
from core.simple_axi4_dual_selected_observation import _EXPECTED as _SIMPLE
from core.verilator_port_evidence import PortEvidence, _resolved_top_parameters, observe_sv_top

def _parameter(name, literal, dtype='int'):
    return {'type': 'VAR', 'name': name, 'isParam': True, 'isGParam': True,
            'isConst': True, 'varType': 'GPARAM', 'dtypeName': dtype,
            'valuep': [{'type': 'CONST', 'name': literal}]}


def test_selected_module_records_exact_defaults_and_explicit_absence():
    assert _resolved_top_parameters([{'type': 'VAR', 'name': 'clk',
                                      'isPrimaryIO': True}]) == ()
    actual = _resolved_top_parameters([
        _parameter('WIDTH', "32'sh8"), _parameter('ENABLE', "1'h1", 'bit')])
    assert [(p.name, p.dtype, p.literal, p.value) for p in actual] == [
        ('WIDTH', 'int', "32'sh8", 8), ('ENABLE', 'bit', "1'h1", 1)]


@pytest.mark.parametrize('bad', [
    _parameter('WIDTH', "32'shxxxxxxxx"),
    {**_parameter('WIDTH', "32'sh8"), 'valuep': []},
    {**_parameter('WIDTH', "32'sh8"), 'isConst': False},
])
def test_unknown_or_unresolved_top_parameter_fails_closed(bad):
    with pytest.raises(ValueError, match='top parameter'):
        _resolved_top_parameters([bad])


def test_duplicate_top_parameter_fails_closed():
    with pytest.raises(ValueError, match='duplicate'):
        _resolved_top_parameters([_parameter('WIDTH', "32'sh8"),
                                  _parameter('WIDTH', "32'sh8")])


def test_strict_observer_attaches_tool_values_and_rejects_unknown(monkeypatch, tmp_path):
    source = tmp_path / 'core.sv'
    source.write_text('module core; endmodule\n')
    statements = [_parameter('WIDTH', "32'sh8")]

    def tool(argv, **_kwargs):
        netlist = argv[argv.index('--json-only-output') + 1]
        tree = {'modulesp': [{'type': 'MODULE', 'name': 'core', 'stmtsp': statements}],
                'miscsp': [{'type': 'TYPETABLE', 'typesp': []}]}
        with open(netlist, 'w', encoding='utf-8') as output:
            json.dump(tree, output)
        return subprocess.CompletedProcess(argv, 0, '', '')

    monkeypatch.setattr('core.verilator_port_evidence.subprocess.run', tool)
    kwargs = {'protocol': 'unclassified', 'require_resolved_parameters': True}
    result = observe_sv_top([source], 'core', **kwargs)
    assert result.status == 'ok'
    assert [(p.name, p.value) for p in result.resolved_parameters] == [('WIDTH', 8)]
    statements[:] = [_parameter('WIDTH', "32'shxxxxxxxx")]
    rejected = observe_sv_top([source], 'core', **kwargs)
    assert rejected.status == 'unsupported'
    assert rejected.interface is None
    statements[:] = []
    absent = observe_sv_top([source], 'core', **kwargs)
    assert absent.status == 'ok' and absent.resolved_parameters == ()
    compatible = observe_sv_top([source], 'core', protocol='unclassified')
    assert compatible.status == 'ok' and compatible.resolved_parameters is None


@pytest.mark.parametrize('ports,admit', [
    (AHB_SINGLE_PORTS, admit_ahb_single_observation),
    (AXI4LITE_SINGLE, admit_axi4lite_single_observation),
    (AXI4LITE_DUAL, admit_axi4lite_dual_observation),
    (SIMPLE_SINGLE, admit_selected_simple_axi4),
    (SIMPLE_DUAL, admit_selected_simple_axi4_dual),
])
def test_named_sv_admission_requires_explicit_parameter_record(tmp_path, ports, admit):
    source = tmp_path / 'core.sv'
    source.write_text('module fixture_core; endmodule\n')
    path = str(source)
    observed = PortEvidence(
        'ok', 'pure selected top evidence',
        InterfaceSpec('interface-spec/v1', 'unclassified',
                      tuple(PortSpec(name, direction, width, 'other')
                            for name, (direction, width) in ports.items())),
        ('verilator', '--json-only', '--top-module', 'fixture_core', path),
        ((path, hashlib.sha256(source.read_bytes()).hexdigest()),),
        (),
    )
    admitted = admit(observed, legacy_two_memory=False)
    assert admitted.status == 'admitted', admitted.reason
    missing = admit(replace(observed, resolved_parameters=None),
                    legacy_two_memory=False)
    assert missing.status == 'unsupported'
    assert 'resolved parameter evidence' in missing.reason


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


def _admission(protocol: str) -> SelectedInterfaceAdmission:
    names = _LITE if protocol == 'axi4-lite' else _SIMPLE
    data = tuple(sorted(name for name in names if name.startswith('DATA_')))
    primary = tuple(sorted(name for name in names
                           if name not in ('clk_i', 'rst_ni') and not name.startswith('DATA_')))
    groups = (('clock', ('clk_i',)), ('data', data),
              ('instruction', ()), ('other', primary),
              ('reset', ('rst_ni',)), ('unified', ()))
    topology = TopologyEvidence('observed_distinct_cpu_endpoints',
                                'Exact endpoints, primary traffic unclassified.',
                                groups, False, physical_storage='unknown')
    return SelectedInterfaceAdmission('admitted', 'Exact selected top.',
                                      protocol, topology)


def test_both_named_dual_public_capabilities_keep_role_unproved():
    for protocol in ('axi4-lite', 'simple-axi4'):
        result = assess_named_axi_dual_role_scope(_admission(protocol))
        assert (result.status, result.public_capability_admitted,
                result.p2a_role_certified) == ('role_unproved', True, False)
        assert 'source-bound' in result.reason


def test_role_label_or_non_named_admission_cannot_certify():
    admitted = _admission('simple-axi4')
    changed_groups = tuple((name, ('ARADDR',) if name == 'instruction' else ports)
                           for name, ports in admitted.topology.port_names_by_role)
    mislabeled = replace(admitted, topology=replace(
        admitted.topology, port_names_by_role=changed_groups))
    assert assess_named_axi_dual_role_scope(mislabeled).status == 'unsupported'
    assert not assess_named_axi_dual_role_scope(mislabeled).p2a_role_certified
    assert assess_named_axi_dual_role_scope(
        replace(admitted, protocol='wishbone-classic')).status == 'unsupported'
    assert assess_named_axi_dual_role_scope(None).status == 'unsupported'


def test_same_size_renamed_endpoint_cannot_claim_named_capability():
    admitted = _admission('axi4-lite')
    changed_groups = tuple((name, ('DATA_UNKNOWN',) + ports[1:]
                            if name == 'data' else ports)
                           for name, ports in admitted.topology.port_names_by_role)
    renamed = replace(admitted, topology=replace(
        admitted.topology, port_names_by_role=changed_groups))
    result = assess_named_axi_dual_role_scope(renamed)
    assert (result.status, result.public_capability_admitted,
            result.p2a_role_certified) == ('unsupported', False, False)


def test_selected_split_topology_keeps_legacy_and_storage_separate(tmp_path):
    source = tmp_path / "selected.sv"
    source.write_text(
        "module selected(input logic clk_i, input logic rst_i, "
        "output logic [31:0] instr_addr_o, output logic [31:0] data_addr_o); "
        "assign instr_addr_o = 32'h0; assign data_addr_o = 32'h4; endmodule\n",
        encoding="utf-8",
    )
    observed = observe_sv_top(
        (source,), "selected", protocol="wishbone-classic",
        roles={"clk_i": "clock", "rst_i": "reset",
               "instr_addr_o": "instruction", "data_addr_o": "data"},
    )
    assert observed.status == "ok", observed.reason
    split = assess_tool_observed_roles(observed, legacy_two_memory=False)
    assert split.status == "observed_split_roles"
    assert split.observation_kind == "verilator_json"
    assert split.legacy_role_disagreement is True
    assert split.physical_storage == "unknown"
    assert dict(split.port_names_by_role)["instruction"] == ("instr_addr_o",)
    assert assess_tool_observed_roles(observed, legacy_two_memory=True).legacy_role_disagreement is False

    # Neither a failed observation nor an unbound interface can claim topology.
    assert assess_tool_observed_roles(replace(observed, status="unsupported")).status == "unsupported"
    assert assess_tool_observed_roles(replace(observed, source_hashes=())).status == "unknown"

    source.write_text(source.read_text(encoding="utf-8") + "// changed after observation\n",
                      encoding="utf-8")
    stale = assess_tool_observed_roles(observed, legacy_two_memory=False)
    assert stale.status == "unknown"
    assert stale.legacy_role_disagreement is None
    assert stale.port_names_by_role == ()


def test_vhdl_observation_pins_remain_fresh_at_topology_admission(tmp_path):
    source = tmp_path / "top.vhd"
    source.write_text(
        "library ieee; use ieee.std_logic_1164.all; "
        "entity bus_top is port (clk: in std_logic; "
        "addr_o: out std_logic_vector(31 downto 0)); end; "
        "architecture rtl of bus_top is begin addr_o <= (others => clk); end;\n",
        encoding="utf-8",
    )
    observed = observe_vhdl_top((source,), "bus_top", protocol="wishbone-classic",
                                roles={"clk": "clock", "addr_o": "unified"})
    assert observed.status == "ok", observed.reason
    assert len(observed.source_hashes) == 1
    result = assess_tool_observed_roles(observed, legacy_two_memory=True)
    assert result.status == "observed_unified_role"
    assert result.legacy_role_disagreement is True
    assert result.physical_storage == "unknown"
    assert result.observation_kind == "ghdl_xml_synth_json"
    assert assess_tool_observed_roles(replace(observed, source_hashes=())).status == "unknown"

    source.write_text(source.read_text(encoding="utf-8") + "-- changed after observation\n",
                      encoding="utf-8")
    stale = assess_tool_observed_roles(observed, legacy_two_memory=True)
    assert stale.status == "unknown"
    assert stale.legacy_role_disagreement is None
    assert stale.port_names_by_role == ()

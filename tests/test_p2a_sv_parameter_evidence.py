"""Finite controls for the selected SV top's resolved parameter record."""

import pytest
import json
import subprocess

from core.verilator_port_evidence import _resolved_top_parameters, observe_sv_top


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

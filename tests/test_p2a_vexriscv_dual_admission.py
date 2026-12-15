"""Pure replay controls for one pinned original VexRiscv top."""

from copy import deepcopy
import json
from pathlib import Path

from core.vexriscv_dual_admission import (
    admit_pinned_vexriscv_dual, pinned_vexriscv_roles,
)


_CONFIG = Path('/home/gabcro/Code/Processor_CI/RV-Bench/config/cores/VexRiscv.json')
_CHECKOUT = Path('/home/gabcro/Code/Processor_CI/RV-Bench/cores/VexRiscv')
_SAVED = Path(__file__).resolve().parents[1] / 'core/data/p2a-vex-top-observation-2026-12-14.json'


def test_pinned_vexriscv_topology_and_fail_closed_mutations(tmp_path):
    roles = pinned_vexriscv_roles()
    admitted = admit_pinned_vexriscv_dual(_CONFIG, _CHECKOUT, _SAVED, roles)
    assert admitted.status == 'admitted', admitted.reason
    topology = admitted.topology
    assert topology is not None
    assert topology.status == 'observed_split_roles'
    assert topology.legacy_two_memory is True
    assert topology.legacy_role_disagreement is False
    assert topology.physical_storage == 'unknown'
    groups = dict(topology.port_names_by_role)
    assert len(groups['instruction']) == len(groups['data']) == 11
    assert groups['clock'] == ('clk',)
    assert groups['reset'] == ('reset',)
    assert groups['other'] == ('externalInterrupt', 'softwareInterrupt', 'timerInterrupt')

    changed_roles = dict(roles)
    changed_roles['iBusWishbone_CYC'] = 'data'
    assert admit_pinned_vexriscv_dual(_CONFIG, _CHECKOUT, _SAVED, changed_roles).status == 'unsupported'

    original = json.loads(_SAVED.read_text())
    mutations = {
        'port name': lambda x: x['top_ports'][3].update(name='dBusWishbone_CYC'),
        'port direction': lambda x: x['top_ports'][3].update(direction='input'),
        'port width': lambda x: x['top_ports'][7].update(width=32),
        'port location': lambda x: x['top_ports'][7].update(loc='e,15:24,15:40'),
        'port type ID': lambda x: x['top_ports'][7].update(dtype='(T)'),
        'source hash': lambda x: x['selected_sources'][0].update(sha256='0' * 64),
        'tool hash': lambda x: x.update(verilator_sha256='0' * 64),
        'argv': lambda x: x['argv'].append('-DSIMULATION'),
        'top parameter': lambda x: x.update(top_override_parameters={'XLEN': 32}),
        'legacy config': lambda x: x.update(config_sha256='0' * 64),
    }
    for label, mutate in mutations.items():
        changed = deepcopy(original)
        mutate(changed)
        fixture = tmp_path / (label.replace(' ', '_') + '.json')
        fixture.write_text(json.dumps(changed))
        rejected = admit_pinned_vexriscv_dual(_CONFIG, _CHECKOUT, fixture, roles)
        assert rejected.status == 'unsupported', label

"""Pure controls for one pinned VexRiscv original-top protocol shape."""

from copy import deepcopy
import json
from pathlib import Path

from core.vexriscv_dual_protocol import classify_pinned_vexriscv_dual


_CONFIG = Path('/home/gabcro/Code/Processor_CI/RV-Bench/config/cores/VexRiscv.json')
_CHECKOUT = Path('/home/gabcro/Code/Processor_CI/RV-Bench/cores/VexRiscv')
_SAVED = Path(__file__).resolve().parents[1] / 'core/data/p2a-vex-top-observation-2026-12-14.json'


def test_pinned_dual_protocol_and_saved_shape_mutations(tmp_path):
    result = classify_pinned_vexriscv_dual(_CONFIG, _CHECKOUT)
    assert result.status == 'classified', result.reason
    assert result.protocol == 'wishbone-with-cti-bte-err'
    assert result.profile == 'vexriscv-dual-word30-v1'
    assert result.physical_storage == 'unknown'
    instruction, data = result.endpoints
    assert (instruction.name, instruction.address_width, instruction.address_unit,
            instruction.data_width, instruction.cti_width, instruction.bte_width,
            instruction.has_error_input, instruction.write_enabled) == (
        'iBusWishbone', 30, '32-bit word', 32, 3, 2, True, False)
    assert (data.name, data.address_width, data.address_unit,
            data.data_width, data.cti_width, data.bte_width,
            data.has_error_input, data.write_enabled) == (
        'dBusWishbone', 30, '32-bit word', 32, 3, 2, True, True)
    assert 'CTI/BTE burst policy' in result.unsupported
    assert 'ERR response policy' in result.unsupported

    original = json.loads(_SAVED.read_text())
    mutations = {
        'address width': lambda x: x['top_ports'][7].update(width=32),
        'address location': lambda x: x['top_ports'][7].update(loc='e,15:24,15:40'),
        'cti width': lambda x: x['top_ports'][12].update(width=2),
        'bte direction': lambda x: x['top_ports'][13].update(direction='input'),
        'error omission': lambda x: x['top_ports'].pop(11),
        'bus group swap': lambda x: x['top_ports'][3].update(name='dBusWishbone_CYC'),
        'source hash': lambda x: x['selected_sources'][0].update(sha256='0' * 64),
        'tool argv': lambda x: x['argv'].append('-DSIMULATION'),
    }
    for label, mutate in mutations.items():
        changed = deepcopy(original)
        mutate(changed)
        candidate = tmp_path / (label.replace(' ', '_') + '.json')
        candidate.write_text(json.dumps(changed))
        rejected = classify_pinned_vexriscv_dual(_CONFIG, _CHECKOUT, candidate)
        assert rejected.status == 'unsupported', label

    assert classify_pinned_vexriscv_dual(_CONFIG, tmp_path).status == 'unsupported'

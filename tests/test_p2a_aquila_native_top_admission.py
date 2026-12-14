"""Pure pinned Aquila source/Verilator native-top admission controls."""

from copy import deepcopy
import json
from pathlib import Path

from core.aquila_native_top_admission import admit_saved_aquila_native_top
from core.aquila_source_association import AquilaSourceReceipt, _ASSOCIATIONS


SAVED = Path(__file__).resolve().parents[1] / 'docs/p2a-aquila-json-observation-2026-12-14.json'


def test_pinned_native_top_and_adversarial_mutations():
    saved = json.loads(SAVED.read_text())
    source = AquilaSourceReceipt(
        'source_associated', 'Pinned SIMULATION instruction/data associations only.',
        tuple((item['relative'], item['sha256']) for item in saved['source_order']),
        _ASSOCIATIONS,
    )
    admitted = admit_saved_aquila_native_top(source, saved)
    assert admitted.status == 'admitted'
    assert admitted.parameters == (
        ('HART_ID', "32'sh0"), ('XLEN', "32'sh20"), ('CLSIZE', "32'sh100"),
    )
    assert admitted.topology is not None
    assert admitted.topology.status == 'observed_split_roles'
    assert admitted.topology.physical_storage == 'unknown'
    groups = dict(admitted.topology.port_names_by_role)
    assert 'M_IMEM_data_i' in groups['instruction']
    assert 'M_DMEM_data_i' in groups['data']
    assert 'sim_data_sel_o' in groups['data']
    assert 'M_DEVICE_strobe_o' in groups['other']
    assert admitted.unsupported == ('device', 'cache-line', 'AXI bridge')

    changes = (
        lambda r: r['top_ports'][6].__setitem__('width', 32),
        lambda r: r['top_ports'][3].__setitem__('name', 'M_DMEM_strobe_o'),
        lambda r: r['top_ports'][10].__setitem__('direction', 'INPUT'),
        lambda r: r['top_parameters'][2].__setitem__('resolved_literal', "32'sh20"),
        lambda r: r['source_order'][6].__setitem__('sha256', '0' * 64),
        lambda r: r.__setitem__('patched_top_sha256', '0' * 64),
        lambda r: r['argv'].__setitem__(8, '-DOTHER'),
        lambda r: r['top_ports'][3].__setitem__('source_relative', 'wrong.v'),
    )
    for change in changes:
        mutant = deepcopy(saved)
        change(mutant)
        assert admit_saved_aquila_native_top(source, mutant).status == 'unsupported'
    changed_source = AquilaSourceReceipt(
        'source_associated', source.reason, source.source_hashes,
        source.associations[:-1] + (('data_response', 'M_IMEM_done_i', 'p_d_ready'),),
    )
    assert admit_saved_aquila_native_top(changed_source, saved).status == 'unsupported'

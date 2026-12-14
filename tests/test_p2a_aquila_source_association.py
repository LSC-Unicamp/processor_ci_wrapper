"""One pinned Aquila source association and a selected-byte mutation control."""

from pathlib import Path

from core import aquila_source_association as candidate


def test_aquila_source_receipt_rejects_selected_source_drift(monkeypatch):
    rv_bench = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
    checkout = rv_bench / 'cores/Aquila'
    config = rv_bench / 'config/cores/Aquila.json'
    patch = rv_bench / 'overlay/_repos/Aquila/patches/Aquila.patch'
    accepted = candidate.observe_pinned_aquila_source(config, checkout, patch)
    assert accepted.status == 'source_associated', accepted.reason
    assert len(accepted.source_hashes) == 27
    assert ('instruction_request', 'p_i_strobe', 'M_IMEM_strobe_o') in accepted.associations
    assert ('data_request', 'p_d_strobe', 'M_DMEM_strobe_o') in accepted.associations
    assert accepted.unsupported == ('device', 'cache-line')
    assert accepted.physical_storage == 'unknown'

    original = candidate._hash_regular_source
    selected = checkout / 'hw/ip_repo/aquila/hdl/core_rtl/aquila_top.v'

    def changed_source(path):
        return '0' * 64 if Path(path) == selected else original(path)

    monkeypatch.setattr(candidate, '_hash_regular_source', changed_source)
    rejected = candidate.observe_pinned_aquila_source(config, checkout, patch)
    assert rejected.status == 'unsupported'
    assert 'selected source changed' in rejected.reason
    assert not rejected.associations

"""Pure controls for the private ACT RAM and printer map."""

import hashlib

import pytest

from scripts.qualification.support import act_memory_map as mapping


def test_exact_printer_and_ram_replay_do_not_alias():
    assert mapping.classify_data_address(0x10000000, True) == 'printer'
    assert mapping.classify_data_address(0x10000000, False) == 'invalid'
    assert mapping.classify_data_address(0x10000004, True) == 'invalid'
    assert mapping.classify_data_address(mapping.RAM_BYTES - 1, False) == 'ram'
    image = b'00000000\n' * (mapping.RAM_BYTES // 4)
    edges = [
        {'address': 4, 'write': 1, 'mask': 2, 'wdata': 0x0000AB00},
        {'address': 0x10000000, 'write': 1, 'mask': 15, 'wdata': 10},
    ]
    correct = mapping.replay_data_writes(
        image, edges, [{'address': 0, 'value': 0}, {'address': 4, 'value': 0xAB00}])
    assert correct['printer_bytes'] == [10]
    assert correct['first_invalid'] is None
    assert correct['first_final_mismatch'] is None
    aliased = mapping.replay_data_writes(image, edges, [{'address': 0, 'value': 10}])
    assert aliased['first_final_mismatch'] == {
        'index': 0, 'address': 0, 'observed': 10, 'expected': 0}
    invalid = mapping.replay_data_writes(image, edges + [
        {'address': 0x10000004, 'write': 1, 'mask': 15, 'wdata': 1}], [])
    assert invalid['first_invalid']['index'] == 2


def test_top_replacement_requires_exact_pinned_single_block(monkeypatch):
    old = 'module verification_top;\nlegacy block\nendmodule\n'
    expected = old.replace('legacy block', mapping.MAPPED_MEMORY)
    monkeypatch.setattr(mapping, 'LEGACY_TOP_SHA256', hashlib.sha256(old.encode()).hexdigest())
    monkeypatch.setattr(mapping, 'MAPPED_TOP_SHA256', hashlib.sha256(expected.encode()).hexdigest())
    assert mapping.map_private_top(old, 'legacy block') == expected
    with pytest.raises(ValueError):
        mapping.map_private_top(old.replace('legacy block', 'changed'), 'legacy block')
    with pytest.raises(ValueError):
        mapping.map_private_top(old, 'endmodule')

"""Pure review of the saved, bounded CV32E40S passive RVFI capture."""

import gzip
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from p0_cv32e40s_passive_rvfi import compare_prefix  # noqa: E402


def _load(name: str) -> dict:
    path = ROOT / 'docs' / name
    return json.loads(gzip.decompress(path.read_bytes()) if name.endswith('.gz') else path.read_bytes())


def test_reference_and_two_bounded_failures() -> None:
    initial = _load('p0a-cv32e40s-passive-rvfi-checkpoint.json.gz')
    settled = _load('p0a-cv32e40s-passive-rvfi-post-write-checkpoint.json.gz')
    prior = _load('p0a-cv32e40s-arch-differential-corrected-2026-12-10.json')

    assert initial['status'] == settled['status'] == 'captured'
    assert initial['reference_unchanged'] and settled['reference_unchanged']
    assert initial['private_top_sha256'] == settled['private_top_sha256']
    assert initial['image_sha256'] == settled['image_sha256'] == prior['program']['image_sha256']
    assert initial['selected_files'] == settled['selected_files']
    assert initial['includes'] == settled['includes']
    assert initial['private_cpp_sha256'] != settled['private_cpp_sha256']

    for report in (initial, settled):
        c = report['variants']['C']
        assert c['wrapper_sha256'] == prior['variants']['C']['wrapper_sha256']
        assert c['prior_parser']['final_state'] == prior['variants']['C']['final_state']
        expected = prior['variants']['C']
        assert c['prior_parser']['accepted_bus_events'][:len(expected['accepted_bus_events'])] == expected['accepted_bus_events']
        assert c['prior_parser']['register_effects'][:len(expected['register_effects'])] == expected['register_effects']
        assert all(item['returncode'] == 0 for item in c['commands'])
        assert c['resource_gate']['mem_available_kib'] >= 12 * 1024 * 1024
        assert c['resource_gate']['tmp_free_bytes'] >= 4 * 1024 * 1024 * 1024

    assert initial['variants']['C']['terminal_bound_snapshot']['tohost_word'] == '00000000'
    c = settled['variants']['C']
    assert c['terminal_bound_snapshot']['tohost_word'] == '00000001'
    assert c['retired_mem_writes'][-2]['address'] == '00020020'
    assert c['retired_mem_writes'][-2]['value'] == '00000001'
    assert c['retired_mem_writes'][-2]['mask'] == 'f'

    for label, order, pc, insn in (
        ('A', 29, '00041104', '24832823'),
        ('B', 2546, '000034fc', '0000100f'),
    ):
        subject = initial['variants'][label]
        assert subject['status'] == 'signature_missing'
        assert subject['terminal_bound_snapshot']['tohost_word'] == '00000000'
        assert len(subject['terminal_bound_snapshot']['gpr']) == 32
        assert all(item['returncode'] == 0 for item in subject['commands'])
        assert subject['retired_mem_writes'] == [
            write for write in c['retired_mem_writes'] if write['order'] <= len(subject['retired'])
        ]
        difference = compare_prefix(subject['retired'], c['retired'])
        assert difference['kind'] == 'missing_reference_retirement_within_bound'
        assert difference['ordinal'] == order
        assert difference['reference']['pc'] == pc
        assert difference['reference']['insn'] == insn

    def normalized_commands(variant: dict) -> list[list[str]]:
        work = str(Path(variant['commands'][0]['cwd']).parent)
        return [[arg.replace(work, '<work>') for arg in command['argv']]
                for command in variant['commands']]

    commands = normalized_commands(initial['variants']['C'])
    for variant in (*initial['variants'].values(), settled['variants']['C']):
        assert normalized_commands(variant) == commands


def test_prefix_comparison_rejects_changed_retirement() -> None:
    reference = [{'order': 1, 'pc': '00000000'}, {'order': 2, 'pc': '00000004'}]
    changed = [reference[0], {'order': 2, 'pc': '00000008'}]
    result = compare_prefix(changed, reference)
    assert result['kind'] == 'different_retirement'
    assert result['ordinal'] == 2
    assert compare_prefix(reference[:1], reference)['kind'] == 'missing_reference_retirement_within_bound'

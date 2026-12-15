"""Pure ACT delayed-ACK request/response contract controls."""

import gzip
import json
import copy
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import cv32e40s_act_breadth as breadth
from scripts.qualification.oracles.act_wait_schedule import delayed_top, parse_wait_samples, verify_wait_samples
from scripts.qualification.oracles.act_obi_parity import PORTS, corrected_private_wrapper
from scripts.qualification.oracles.act_terminal_drain import TOP_SHA256, terminal_cpp, terminal_top
from scripts.qualification.oracles.act_seeded_compare import compare_seeded


def test_wait_transform_preserves_zero_delay_receipt_and_map():
    bench = Path('/tmp/rv-bench-p1c-act-breadth')
    if not bench.is_dir():
        pytest.skip('pinned ACT bench unavailable')
    _, cases, base, *_ = breadth.preflight(bench)
    saved = json.loads(gzip.decompress((ROOT /
        'docs/p1c-act-I-sw-00-corrected-map-2026-12-13.json.gz').read_bytes()))
    zero = breadth.observed_top(base, cases['I-sw-00']['tohost'])
    assert breadth.sha(zero.encode()) == saved['private_top_sha256']
    fixed = breadth.observed_top(base, cases['I-sw-00']['tohost'], wait_profile='fixed2')
    seeded = breadth.observed_top(base, cases['I-sw-00']['tohost'], wait_profile='seeded')
    assert fixed != zero != seeded
    for top in (fixed, seeded):
        assert top.count('32\'h10000000') == 1
        assert top.count('if (data_mem_ack && printer_write)') == 1
        assert top.count('if (data_mem_ack && data_ram && data_mem_we)') == 1
        assert top.count('!core_served') >= 2 and top.count('!data_served') >= 2
        assert top.count('WAIT_SAMPLE:') == 2
    assert 'localparam integer ACT_WAIT = 2;' in fixed
    assert 'localparam integer ACT_WAIT = -1;' in seeded
    assert breadth.sha(fixed.encode()) == (
        'cd0a3fc8644bdeda1ffd0f044bbe381b97cc8bd0119767cb314237841291bde0')
    diagnostic = breadth.observed_top(base, cases['I-sw-00']['tohost'],
                                      wait_profile='fixed2', diagnose_fixed2=True)
    assert diagnostic != fixed and diagnostic.count('OBI_DIAG:') == 1
    assert diagnostic.count('TRAP_DIAG:') == 1
    assert diagnostic.count('ptop.instr_rvalid_q') == 1
    with pytest.raises(ValueError, match='unsupported'):
        breadth.observed_top(base, cases['I-sw-00']['tohost'], wait_profile='fixed0')
    with pytest.raises(ValueError, match='pinned'):
        delayed_top(zero + '\n', 'fixed2')


def test_fixed_wait_rearms_identical_obi_handshakes_and_cancels_ungranted_request():
    def row(tick, port, request, ack, address):
        return f'WAIT_SAMPLE:{tick},{port},{request},{ack},{address:08x},0,f,00000000'

    core = [(1, 0, 0), (1, 0, 0), (1, 1, 0), (1, 0, 0),
            (1, 0, 0), (1, 1, 0), (1, 0, 4), (1, 0, 4),
            (1, 1, 4), (0, 0, 4)]
    data = [(1, 0, 8), (0, 0, 8), (1, 0, 12), (1, 0, 12),
            (1, 1, 12), (1, 0, 12), (0, 0, 12), (0, 0, 12),
            (0, 0, 12), (0, 0, 12)]
    raw = '\n'.join(row(tick, 'C', *c) + '\n' + row(tick, 'D', *d)
                    for tick, (c, d) in enumerate(zip(core, data)))
    samples = parse_wait_samples(raw)
    result = verify_wait_samples(samples, 'fixed1')
    assert result['first_mismatch'] is None
    assert result['ports'] == {
        'C': {'captures': 3, 'grants': 3, 'cancellations': 0},
        'D': {'captures': 3, 'grants': 1, 'cancellations': 2}}

    held_duplicate = [dict(sample) for sample in samples]
    held_duplicate[6]['ack'] = 1  # new identical CORE request has not waited
    assert verify_wait_samples(held_duplicate, 'fixed1')['first_mismatch']['tick'] == 3
    early_change = [dict(sample) for sample in samples]
    early_change[2]['address'] = 4  # CORE changes before its first ACK
    assert verify_wait_samples(early_change, 'fixed1')['first_mismatch']['reason'] == (
        'request_changed_before_ack')
    with pytest.raises(ValueError, match='missing'):
        verify_wait_samples(samples[:-1], 'fixed1')


def test_failed_run_preserves_core_edges_when_data_never_starts():
    raw = 'CORE_EDGE:12,0,00000000,f,00000000,0003b097\n'
    with pytest.raises(RuntimeError, match='missing or unordered data'):
        breadth.parse_edge_records(raw)
    partial = breadth.parse_edge_records(raw, require_both_ports=False)
    assert partial['response_edges']['core'][0]['rdata'] == 0x0003B097
    assert partial['response_edges']['data'] == []


def test_private_obi_parity_control_has_exact_four_source_bound_changes():
    bench = Path('/tmp/rv-bench-p1c-act-breadth')
    if not bench.is_dir():
        pytest.skip('pinned ACT bench unavailable')
    manifest, *_ = breadth.preflight(bench)
    original = breadth.passive.prior.git(
        bench, 'show', f'{manifest["rv_bench_revision"]}:{breadth.passive.prior.OLD_PATH}')
    corrected = corrected_private_wrapper(original)
    assert breadth.sha(corrected) == (
        'a956e7efae78fbc3b01716d5e10f610453136d50b512b73fa6c2f06ff3d17a20')
    restored = corrected.decode()
    for before, after in PORTS.items():
        assert restored.count(after) == 1
        restored = restored.replace(after, before, 1)
    assert restored.encode() == original
    with pytest.raises(ValueError, match='pinned'):
        corrected_private_wrapper(original + b'\n')


def test_fixed2_terminal_drain_waits_for_accepted_and_retired_tohost_store():
    bench = Path('/tmp/rv-bench-p1c-act-breadth')
    if not bench.is_dir():
        pytest.skip('pinned ACT bench unavailable')
    _, cases, top, cpp, old_tohost, *_ = breadth.preflight(bench)
    tohost = cases['I-sw-00']['tohost']
    observed = breadth.observed_top(top, tohost, wait_profile='fixed2')
    drained = breadth.observed_top(top, tohost, wait_profile='fixed2',
                                   drain_tohost=True)
    assert drained == terminal_top(observed)
    assert breadth.sha(drained.encode()) == (
        '36c114a784dd4a136295b0563128dd9beb9c25a9b9732b02768f4eb2520d172e')
    assert drained.count('output logic tohost_retired_mon') == 1
    assert drained.count('rvfi_mem_addr_local[slot*32 +: 32] == 32\'d107424') == 1
    assert drained.count('rvfi_mem_wdata_local[slot*32 +: 32] == 32\'d1') == 1
    assert drained.count('rvfi_mem_wmask_local[slot*4 +: 4] != 0') == 1

    cpp = breadth.replace_once(cpp, f'top.addr == {old_tohost}',
                               f'top.addr == {tohost}')
    cpp = breadth.passive.monitor_cpp_after_tohost(cpp, tohost)
    changed = terminal_cpp(cpp)
    assert breadth.sha(changed.encode()) == (
        'f4c34c187027924416f91a0995473d2733e336a1996fd299a7782d2418f76d5b')
    assert changed.count('top.we && top.data_ack_mon && top.addr == 107424') == 1
    assert changed.count('tohost_retired_cycle = cycle;') == 1
    assert changed.count('cycle > tohost_retired_cycle') == 1
    assert 'int tohost_retired_cycle = -1;' in changed
    assert changed.count('TOHOST_RVFI_DRAIN_TIMEOUT:') == 1
    assert 'cycle >= tohost_cycle + 64' in changed
    assert 'cycle >= tohost_cycle + 8' not in changed
    with pytest.raises(ValueError, match='pinned'):
        terminal_top(observed + '\n')
    with pytest.raises(ValueError, match='pinned'):
        terminal_cpp(cpp + '\n')


@pytest.mark.parametrize('profile', ('fixed1', 'fixed5', 'seeded', 'seeded_alt'))
def test_additional_delayed_profiles_use_exact_terminal_monitor(profile):
    bench = Path('/tmp/rv-bench-p1c-act-breadth')
    if not bench.is_dir():
        pytest.skip('pinned ACT bench unavailable')
    _, cases, top, *_ = breadth.preflight(bench)
    tohost = cases['I-sw-00']['tohost']
    observed = breadth.observed_top(top, tohost, wait_profile=profile)
    assert breadth.sha(observed.encode()) == TOP_SHA256[profile]
    drained = breadth.observed_top(top, tohost, wait_profile=profile,
                                   drain_tohost=True)
    assert drained == terminal_top(observed, profile)
    assert drained.count('output logic tohost_retired_mon') == 1
    with pytest.raises(ValueError, match='pinned'):
        terminal_top(observed, 'fixed2')


def test_seeded_alternate_replays_a_distinct_pinned_wait_schedule():
    def rows(grant_tick):
        return [dict(tick=tick, port=port, request=int(port == 'C'),
                     ack=int(port == 'C' and tick == grant_tick), address=0,
                     write=0, mask=15, data=0)
                for tick in range(9) for port in ('C', 'D')]

    assert verify_wait_samples(rows(7), 'seeded')['first_mismatch'] is None
    assert verify_wait_samples(rows(6), 'seeded_alt')['first_mismatch'] is None
    assert verify_wait_samples(rows(7), 'seeded_alt')['first_mismatch'] is not None
    assert verify_wait_samples(rows(6), 'seeded')['first_mismatch'] is not None


def test_seeded_receipt_comparator_requires_oracles_and_separates_timing():
    saved = json.loads(gzip.decompress((ROOT /
        'docs/p1c-act-I-sw-00-fixed2-parity-rearm-drain-logger-2026-12-13.json.gz').read_bytes()))
    first = copy.deepcopy(saved)
    first['wait_profile'] = 'seeded'
    second = copy.deepcopy(first)
    raw = 'WAIT_SAMPLE:0,C,1,0,00000000,0,f,00000000\n'
    same = compare_seeded(first, second, raw, raw, same_seed=True)
    assert same['passed'] and same['comparisons']['all_bus_edges_equal']

    second['wait_profile'] = 'seeded_alt'
    second['private_top_sha256'] = 'alternate-source-pin'
    second['response_edges']['data'][0]['tick'] += 1
    different = compare_seeded(first, second, raw,
                               raw.replace('WAIT_SAMPLE:0', 'WAIT_SAMPLE:1'),
                               same_seed=False)
    assert different['passed'] and different['comparisons']['data_bus_without_tick']
    assert not compare_seeded(first, second, raw, raw, same_seed=False)['passed']
    second['retired_mem_writes'][0]['value'] = 'deadbeef'
    assert not compare_seeded(first, second, raw, 'WAIT_SAMPLE:1',
                              same_seed=False)['passed']
    second['image_sha256'] = 'changed-input'
    with pytest.raises(ValueError, match='pin differs'):
        compare_seeded(first, second, raw, 'WAIT_SAMPLE:1', same_seed=False)

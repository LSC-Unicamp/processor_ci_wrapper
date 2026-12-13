"""One-receipt public ACT case qualification stays separate from smoke."""

import gzip
import hashlib
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from p1c_act_qualify_case import main, qualify, run_live_isw, run_candidate  # noqa: E402
from p1c_act_t04_saved_oracle import compare_all_load_results, compare_body_loads  # noqa: E402


RECEIPTS = {
    'I-sw-00': 'p1c-act-I-sw-00-seeded-baseline-a-2026-12-13.json.gz',
    'I-sb-00': 'p1c-act-I-sb-00-corrected-map-2026-12-13.json.gz',
    'I-sh-00': 'p1c-act-I-sh-00-corrected-map-2026-12-13.json.gz',
    'I-beq-00': 'p1c-act-I-beq-00-corrected-map-2026-12-13.json.gz',
    'I-jal-00': 'p1c-act-I-jal-00-corrected-map-2026-12-13.json.gz',
    'I-jalr-00': 'p1c-act-I-jalr-00-corrected-map-2026-12-13.json.gz',
}


def test_each_selected_case_has_one_pinned_directed_receipt_and_two_stages():
    for name, filename in RECEIPTS.items():
        receipt = ROOT / 'docs' / filename
        result = qualify(name, receipt)
        assert result['status_level'] == 'directed', (name, result)
        assert result['legacy_signature_status'] == 'smoke_only'
        assert result['receipt_sha256'] == hashlib.sha256(receipt.read_bytes()).hexdigest()
        assert result['first_failure'] is None
        assert result['oracle']['status'] == 'directed_saved'
        if name == 'I-sw-00':
            assert result['oracle']['independent_sail_body'] == {
                'body_instructions': 1087, 'body_stores': 97, 'first_mismatch': None}
        assert [row['stage'] for row in result['stages']] == ['compile', 'run']
        assert [row['returncode'] for row in result['stages']] == [0, 0]
        assert all(row['argv'] for row in result['stages'])
        if name in ('I-sb-00', 'I-sh-00'):
            assert result['raw_capture_status'] == (
                'captured_nonpass' if name == 'I-sb-00' else 'captured_completion')
            assert result['oracle']['body_stores'] == (
                162 if name == 'I-sb-00' else 158)
            assert result['oracle']['trap_stores'] == 8
            assert result['oracle']['selected_signature_write_bytes'] > 0


def test_wrong_case_and_changed_body_fail_without_promoting_smoke(tmp_path):
    beq = ROOT / 'docs' / RECEIPTS['I-beq-00']
    wrong_case = qualify('I-jal-00', beq)
    assert wrong_case['status_level'] == 'failed'
    assert wrong_case['first_failure']['path'] == 'qualification'
    assert wrong_case['legacy_signature_status'] == 'smoke_only'

    record = json.loads(gzip.decompress(beq.read_bytes()))
    row = next(i for i, event in enumerate(record['retired'])
               if event['pc'] == '00001018' and not event['trap'])
    record['retired'][row + 1]['pc'] = '00001020'
    record['retired'][row + 1]['insn'] = record['retired'][row + 2]['insn']
    changed = tmp_path / 'changed.json.gz'
    changed.write_bytes(gzip.compress((json.dumps(record, sort_keys=True) + '\n').encode(), mtime=0))
    result = qualify('I-beq-00', changed)
    assert result['status_level'] == 'failed'
    assert result['first_failure']['path'].endswith('body[1]')
    assert result['stages'][0]['returncode'] == result['stages'][1]['returncode'] == 0
    assert result['legacy_signature_status'] == 'smoke_only'

    unsupported = qualify('I-add-00', beq)
    assert unsupported['status_level'] == 'unsupported'
    assert unsupported['first_failure']['path'] == 'qualification'
    missing = qualify('I-sw-00', tmp_path / 'absent.json.gz')
    assert missing['status_level'] == 'failed'
    assert missing['first_failure']['path'] == 'qualification'


def test_new_cli_writes_one_versioned_report_without_replacing_it(tmp_path, monkeypatch):
    report = tmp_path / 'result.json'
    args = ['p1c_act_qualify_case.py', '--case', 'I-sw-00', '--receipt',
            str(ROOT / 'docs' / RECEIPTS['I-sw-00']), '--output', str(report)]
    monkeypatch.setattr(sys, 'argv', args)
    assert main() == 0
    saved = json.loads(report.read_bytes())
    assert saved['schema'] == 'p1c-act-per-case-qualification/v1'
    assert saved['status_level'] == 'directed'
    try:
        main()
    except FileExistsError:
        pass
    else:
        raise AssertionError('qualification command replaced an existing report')


def test_t05_corrected_replay_keeps_raw_nonpass_and_rejects_bus_mutations(tmp_path):
    source = ROOT / 'docs' / RECEIPTS['I-sb-00']
    record = json.loads(gzip.decompress(source.read_bytes()))
    assert record['status'] == 'captured_nonpass'
    writes = [index for index, edge in enumerate(record['response_edges']['data'])
              if edge['write']]
    body = next(index for index in writes if record['response_edges']['data'][index]['mask'] != 15)
    changed = json.loads(gzip.decompress(source.read_bytes()))
    changed['response_edges']['data'][body]['wdata'] ^= 1 << (
        8 * (changed['response_edges']['data'][body]['address'] & 3))
    path = tmp_path / 'wrong-body.json.gz'
    path.write_bytes(gzip.compress((json.dumps(changed, sort_keys=True) + '\n').encode(), mtime=0))
    result = qualify('I-sb-00', path)
    assert result['status_level'] == 'failed'
    assert result['raw_capture_status'] == 'captured_nonpass'
    assert result['first_failure']['path'] == 'receipt.sail_store_plan'

    changed = json.loads(gzip.decompress(source.read_bytes()))
    changed['status'] = 'captured_completion'
    path = tmp_path / 'wrong-raw-status.json.gz'
    path.write_bytes(gzip.compress((json.dumps(changed, sort_keys=True) + '\n').encode(), mtime=0))
    result = qualify('I-sb-00', path)
    assert result['status_level'] == 'failed'
    assert result['raw_capture_status'] == 'captured_completion'
    assert result['first_failure']['path'] == 'receipt.execution'

    source = ROOT / 'docs' / RECEIPTS['I-sh-00']
    changed = json.loads(gzip.decompress(source.read_bytes()))
    edge = next(e for e in changed['response_edges']['data']
                if not e['write'] and e['address'] < 524288)
    edge['rdata'] ^= 1
    path = tmp_path / 'wrong-read.json.gz'
    path.write_bytes(gzip.compress((json.dumps(changed, sort_keys=True) + '\n').encode(), mtime=0))
    result = qualify('I-sh-00', path)
    assert result['status_level'] == 'failed'
    assert result['first_failure']['path'] == 'receipt.first_response_mismatch'


def test_live_capture_qualifies_only_its_generated_receipt(tmp_path, monkeypatch):
    source = ROOT / 'docs' / RECEIPTS['I-sw-00']
    receipt = tmp_path / 'new.json.gz'
    calls = []

    def capture(argv, **kwargs):
        calls.append((argv, kwargs))
        receipt.write_bytes(source.read_bytes())
        from subprocess import CompletedProcess
        return CompletedProcess(argv, 0, 'captured\n', '')

    monkeypatch.setattr('p1c_act_qualify_case.subprocess.run', capture)
    result = run_live_isw(receipt)
    assert result['status_level'] == 'directed', result
    assert result['capture']['receipt_pinning'] == 'generated_in_this_invocation'
    assert calls[0][0][-4:] == ['--wait-profile', 'seeded', '--fix-obi-parity',
                                '--drain-tohost']
    assert run_live_isw(receipt)['status_level'] == 'failed'
    assert len(calls) == 1


def test_live_job_pin_or_argv_mutation_fails_before_hash_waiver(tmp_path):
    source = ROOT / 'docs' / RECEIPTS['I-sw-00']
    original = json.loads(gzip.decompress(source.read_bytes()))
    for key, change, expected in (
            ('source_pins', {'core_revision': 'changed'}, 'live.source_pins'),
            ('commands', None, 'live.commands')):
        record = json.loads(json.dumps(original))
        if key == 'commands':
            record['commands'][0]['argv'].append('-Wno-everything')
        else:
            record[key].update(change)
        changed = tmp_path / f'{key}.json.gz'
        changed.write_bytes(gzip.compress((json.dumps(record, sort_keys=True) + '\n').encode(), mtime=0))
        result = qualify('I-sw-00', changed, _generated_here=True)
        assert result['status_level'] == 'failed'
        assert result['first_failure']['path'] == expected
        assert qualify('I-sw-00', changed)['status_level'] == 'failed'


def test_five_pinned_t04_load_cases_replay_without_hdl(tmp_path):
    expected = {'I-lb-00': (334, 'captured_nonpass'),
                'I-lbu-00': (335, 'captured_completion'),
                'I-lh-00': (322, 'captured_completion'),
                'I-lhu-00': (323, 'captured_completion'),
                'I-lw-00': (316, 'captured_completion')}
    for name, (loads, raw_status) in expected.items():
        profile = 'corrected-map' if name == 'I-lw-00' else 'subword'
        path = ROOT / 'docs' / f'p1c-act-{name}-{profile}-2026-12-13.json.gz'
        result = qualify(name, path)
        assert result['status_level'] == 'directed', (name, result)
        assert result['raw_capture_status'] == raw_status
        assert result['oracle']['load_result_replay']['loads'] == loads
        assert result['oracle']['load_result_replay']['first_mismatch'] is None
        assert result['oracle']['retired_write_replay']['first_mismatch'] is None
        assert result['oracle']['independent_sail_body_loads']['first_mismatch'] is None
        assert result['oracle']['terminal_gpr'] == {'first_mismatch': None, 'registers': 32}
        assert result['first_failure'] is None

        changed = tmp_path / f'{name}.json.gz'
        record = json.loads(gzip.decompress(path.read_bytes()))
        record['response_edges']['data'][0]['rdata'] ^= 1
        changed.write_bytes(gzip.compress((json.dumps(record, sort_keys=True) + '\n').encode(), mtime=0))
        failed = qualify(name, changed)
        assert failed['status_level'] == 'failed'
        assert failed['first_failure']['path'] == 'receipt.sha256'


def test_t04_independent_plan_rejects_self_consistent_wrong_load(tmp_path):
    import copy
    path = ROOT / 'docs/p1c-act-I-lw-00-corrected-map-2026-12-13.json.gz'
    saved = json.loads(gzip.decompress(path.read_bytes()))
    plan = json.loads((ROOT / 'tests/fixtures/p1c_act_t04_sail_body_plans.json').read_bytes())[
        'cases']['I-lw-00']['loads']
    changed = copy.deepcopy(saved)
    begin, end = plan['body_range']
    retired = [row for row in changed['retired'] if not row['trap'] and
               int(row['insn'], 16) & 0x7f == 0x03]
    reads = [edge for edge in changed['response_edges']['data'] if not edge['write']]
    index = next(i for i, row in enumerate(retired)
                 if begin <= int(row['pc'], 16) < end and row['rd'] != 0)
    reads[index]['rdata'] ^= 1
    retired[index]['value'] = f"{reads[index]['rdata']:08x}"
    assert compare_all_load_results(changed['retired'], changed['response_edges']['data'])[
        'first_mismatch'] is None
    assert compare_body_loads(plan, changed)['first_mismatch']['field'] == 'result'
    mutant = tmp_path / 'self-consistent-wrong-load.json.gz'
    mutant.write_bytes(gzip.compress((json.dumps(changed, sort_keys=True) + '\n').encode(), mtime=0))
    assert qualify('I-lw-00', mutant)['status_level'] == 'failed'


def test_candidate_same_invocation_keeps_saved_mode_and_job_pins(tmp_path, monkeypatch):
    from subprocess import CompletedProcess
    source = ROOT / 'docs' / RECEIPTS['I-sw-00']
    stdout = ROOT / 'docs/p1c-act-I-sw-00-seeded-baseline-a-2026-12-13.json.stdout.gz'
    candidate = tmp_path / 'candidate.json.gz'

    def capture(argv, source_root):
        candidate.write_bytes(source.read_bytes())
        candidate.with_suffix('.stdout.gz').write_bytes(stdout.read_bytes())
        return CompletedProcess(argv, 0, '', '')

    monkeypatch.setattr('p1c_act_qualify_case._run_candidate_capture', capture)
    result = run_candidate('I-sw-00', candidate, wait_profile='seeded')
    assert result['status_level'] == 'directed', result
    assert result['qualification_mode'] == 'candidate_same_invocation'
    assert result['selected_gate'] == 'T08'
    assert result['seeded_comparison']['passed']
    assert qualify('I-sw-00', source)['status_level'] == 'directed'

    altered = tmp_path / 'changed.json.gz'

    def changed_job(argv, source_root):
        record = json.loads(gzip.decompress(source.read_bytes()))
        record['private_top_sha256'] = '0' * 64
        altered.write_bytes(gzip.compress((json.dumps(record, sort_keys=True) + '\n').encode(), mtime=0))
        altered.with_suffix('.stdout.gz').write_bytes(stdout.read_bytes())
        return CompletedProcess(argv, 0, '', '')

    monkeypatch.setattr('p1c_act_qualify_case._run_candidate_capture', changed_job)
    failed = run_candidate('I-sw-00', altered, wait_profile='seeded')
    assert failed['status_level'] == 'failed'
    assert failed['first_failure']['path'] == 'candidate.private_harness'
    assert run_candidate('I-add-00', tmp_path / 'unsupported.json.gz')['status_level'] == 'unsupported'


def test_candidate_t02_rejects_changed_image_backed_core_ack(tmp_path, monkeypatch):
    from subprocess import CompletedProcess
    source = ROOT / 'docs' / RECEIPTS['I-sw-00']
    stdout = ROOT / 'docs/p1c-act-I-sw-00-seeded-baseline-a-2026-12-13.json.stdout.gz'
    receipt = tmp_path / 'wrong-fetch.json.gz'

    def capture(argv, source_root):
        record = json.loads(gzip.decompress(source.read_bytes()))
        raw = gzip.decompress(stdout.read_bytes()).decode()
        line = next(row for row in raw.splitlines() if row.startswith('CORE_EDGE:'))
        fields = line.split(',')
        fields[-1] = f'{int(fields[-1], 16) ^ 1:08x}'
        altered = raw.replace(line, ','.join(fields), 1).encode()
        record['stdout_sha256'] = hashlib.sha256(altered).hexdigest()
        receipt.write_bytes(gzip.compress((json.dumps(record, sort_keys=True) + '\n').encode(), mtime=0))
        receipt.with_suffix('.stdout.gz').write_bytes(gzip.compress(altered, mtime=0))
        return CompletedProcess(argv, 0, '', '')

    monkeypatch.setattr('p1c_act_qualify_case._run_candidate_capture', capture)
    result = run_candidate('I-sw-00', receipt, wait_profile='seeded')
    assert result['status_level'] == 'failed'
    assert result['first_failure']['path'] == 'candidate.t02_fetch_retire'


def test_candidate_oracles_waive_only_same_run_receipt_hash(tmp_path):
    for name, profile in (('I-beq-00', 'corrected-map'),
                          ('I-sh-00', 'corrected-map'),
                          ('I-lbu-00', 'subword')):
        source = ROOT / 'docs' / f'p1c-act-{name}-{profile}-2026-12-13.json.gz'
        record = json.loads(gzip.decompress(source.read_bytes()))
        changed = tmp_path / f'{name}.json.gz'
        changed.write_bytes(gzip.compress(json.dumps(record, indent=1).encode(), mtime=0))
        assert qualify(name, changed)['status_level'] == 'failed'
        raw = (ROOT / 'docs' /
               f'p1c-act-{name}-{profile}-2026-12-13.json.stdout.gz')
        admitted = qualify(name, changed, _generated_here=True, _same_run_stdout=raw)
        assert admitted['status_level'] == 'directed', (name, admitted)


def test_candidate_keeps_corrected_legacy_lb_nonpass_visible(tmp_path, monkeypatch):
    from subprocess import CompletedProcess
    source = ROOT / 'docs/p1c-act-I-lb-00-subword-2026-12-13.json.gz'
    stdout = ROOT / 'docs/p1c-act-I-lb-00-subword-2026-12-13.json.stdout.gz'
    candidate = tmp_path / 'lb.json.gz'

    def capture(argv, source_root):
        candidate.write_bytes(source.read_bytes())
        candidate.with_suffix('.stdout.gz').write_bytes(stdout.read_bytes())
        return CompletedProcess(argv, 1, '', '')

    monkeypatch.setattr('p1c_act_qualify_case._run_candidate_capture', capture)
    result = run_candidate('I-lb-00', candidate)
    assert result['status_level'] == 'directed', result
    assert result['raw_capture_status'] == 'captured_nonpass'
    assert result['capture']['legacy_comparator_nonpass'] is True
    assert result['t02_fetch_retire']['configured_boot_base'] == 0

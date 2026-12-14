"""Replay the saved prepared final-job and response oracle without HDL work."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

from scripts.p4c_ahb_prepared_final_jobs import response_events


ROOT = Path(__file__).resolve().parents[1]
RECEIPT = ROOT / 'docs/p4c-ahb-prepared-final-jobs-2026-12-14.json'


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def archived(commit: str, name: str) -> bytes:
    return subprocess.run(['git', 'show', f'{commit}:{name}'], cwd=ROOT,
                          capture_output=True, check=True).stdout


def test_public_prepared_sv_vhdl_final_jobs_are_pinned():
    saved = json.loads(RECEIPT.read_text())
    assert saved['schema'] == 'wrapper-p4c-new-prepared-jobs/v1'
    assert saved['foundation'] == '72098688356400470ae56544423d6acce2793b89'
    assert saved['frozen_comparison']['capture_only'] is True
    assert saved['frozen_comparison']['historical_final_job_equality'] == 'unavailable'
    assert saved['frozen_comparison']['same_core_config'] is False
    assert [case['language'] for case in saved['cases']] == ['sv', 'vhdl']
    for case in saved['cases']:
        language = case['language']
        suffix = 'vhd' if language == 'vhdl' else 'sv'
        hashes = case['canonical_input_sha256_before']
        assert hashes == case['canonical_input_sha256_after']
        assert hashes['source'] == sha(archived(saved['foundation'],
            f'core/fixtures/ahb_single_staged_core.{suffix}'))
        assert hashes['adapter'] == sha(archived(saved['foundation'],
            f'internal/ahblite_to_wishbone.{suffix}'))
        wrapper = ROOT / f'tests/fixtures/p4c_ahb_prepared_wrapper.{suffix}'
        assert sha(wrapper.read_bytes()) == case['wrapper_sha256']
        assert case['selected_profile'] == 'ahb32-nonseq-single-okay-v1'
        assert case['binding']['connections'] == {
            name: name for name in ('HADDR', 'HTRANS', 'HWRITE', 'HSIZE', 'HBURST',
                                    'HPROT', 'HMASTLOCK', 'HWDATA', 'HRDATA',
                                    'HREADY', 'HRESP')}
        public = case['public_validator']
        assert public['status'] == 'pass'
        assert all(stage['returncode'] == 0 for stage in public['stages'])
        effective = case['effective_job']
        assert effective['schema'] == 'wrapper-effective-job/v1'
        assert effective['stages'] == public['stages']
        assert effective['config_sha256'] == hashes['config']
        assert effective['wrapper_sha256'] == case['wrapper_sha256']
        assert effective['typed_connections'] == case['binding']['connections']
        assert effective['adapter_generics'] == {
            'HOLD_SINGLE_REQUEST': True, 'REQUIRE_VALID_HTRANS': True,
            'SINGLE_ONLY_RUNTIME_GUARD': True}
        assert effective['memory_images'] == []
        assert len(effective['ordered_compile_inputs']) == 4
        assert [unit['path'] for unit in effective['ordered_compile_inputs']] == (
            public['stages'][0]['argv'][-4:])
        assert all(unit['library'] == ('work' if language == 'vhdl' else None)
                   for unit in effective['ordered_compile_inputs'])
        compile_argv = public['stages'][0]['argv']
        if language == 'sv':
            assert compile_argv[-3:] == [
                '{STAGE_DIR}/fixture.sv', '{SOURCE_ROOT}/core.sv',
                '{WRAPPER_ROOT}/internal/ahblite_to_wishbone.sv']
            assert compile_argv[1:7] == ['--binary', '--timing', '--Wno-fatal',
                                         '-j', '1', '-DSIMULATION']
            assert [s['returncode'] for s in public['stages']] == [0, 0]
        else:
            assert compile_argv[-4:] == [
                '{WRAPPER_ROOT}/internal/ahblite_to_wishbone.vhd',
                '{SOURCE_ROOT}/core.vhd', '{STAGE_DIR}/fixture.vhd',
                '{WRAPPER_ROOT}/core/fixtures/ahb_single_staged_tb.vhd']
            assert [s['returncode'] for s in public['stages']] == [0, 0, 0]


def test_vhdl_selected_response_connections_and_same_identity_pair():
    saved = json.loads(RECEIPT.read_text())
    case = saved['cases'][1]
    wrapper = (ROOT / 'tests/fixtures/p4c_ahb_prepared_wrapper.vhd').read_text()
    adapter_map = wrapper.split('ahb2wb_inst : entity work.ahb_to_wishbone', 1)[1]
    for generic in ('HOLD_SINGLE_REQUEST', 'REQUIRE_VALID_HTRANS',
                    'SINGLE_ONLY_RUNTIME_GUARD'):
        assert re.search(rf'\b{generic}\s*=>\s*true\b', adapter_map)
    core_map = wrapper.split('u_processor : fixture_core', 1)[1]
    for name in ('HRDATA', 'HREADY', 'HRESP'):
        assert len(re.findall(rf'\b{name}\s*=>\s*{name}\b', core_map)) == 1
    pair = case['response_pair']
    assert pair['boundary'] == 'independent response harness on the public staged candidate'
    assert pair['ordered_compile_inputs'] == [
        '{WRAPPER_ROOT}/internal/ahblite_to_wishbone.vhd',
        '{SOURCE_ROOT}/core.vhd', '{STAGE_DIR}/fixture.vhd',
        '{WRAPPER_ROOT}/tests/fixtures/p4c_ahb_selected_response_tb.vhd']
    assert pair['compile_input_sha256']['{STAGE_DIR}/fixture.vhd'] == case['wrapper_sha256']
    assert pair['compile_input_sha256'][pair['ordered_compile_inputs'][-1]] == sha(
        (ROOT / 'tests/fixtures/p4c_ahb_selected_response_tb.vhd').read_bytes())
    assert [s['returncode'] for s in pair['compile_stages']] == [0, 0]
    positive, mutant = pair['variants']
    assert positive['input_sha256_before'] == positive['input_sha256_after'] == (
        mutant['input_sha256_before']) == mutant['input_sha256_after'] == (
        pair['compile_input_sha256'])
    for variant in (positive, mutant):
        output = variant['stage']['stdout'] + variant['stage']['stderr']
        assert response_events(output) == variant['events']
        assert variant['events']['request_samples'] == [
            {'sample': sample, 'addr': '00001040'} for sample in (1, 2, 3)]
    assert positive['stage']['returncode'] == 0
    assert mutant['stage']['returncode'] == 1
    assert positive['events']['response']['value'] == 'A5C31D72'
    assert mutant['events']['response']['value'] == 'A5C31D73'
    assert positive['first_mismatch'] is None
    assert mutant['first_mismatch'] == {'event': 0, 'field': 'value',
                                        'expected': 'A5C31D72', 'observed': 'A5C31D73'}
    assert 'AHB_PUBLIC_VHDL_CORE_COMPLETED' in positive['stage']['stdout']
    assert 'AHB read response mismatch' in mutant['stage']['stdout']
    pos_argv, neg_argv = (v['stage']['argv'] for v in (positive, mutant))
    assert [t for t in pos_argv if not t.startswith('-gCORRUPT=')] == [
        t for t in neg_argv if not t.startswith('-gCORRUPT=')]
    assert '-gCORRUPT=false' in pos_argv and '-gCORRUPT=true' in neg_argv

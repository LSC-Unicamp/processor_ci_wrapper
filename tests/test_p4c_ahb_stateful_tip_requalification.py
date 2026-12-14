"""Replay the new masked-write/readback P4-C AHB receipt without HDL."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from core.ahb_single_staged_validation import _PINS
from scripts.p4c_ahb_stateful_final_jobs import response_events


ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / 'docs/p4c-ahb-prepared-current-tip-2026-12-14.json'
NEW = ROOT / 'docs/p4c-ahb-prepared-stateful-tip-2026-12-14.json'


def test_current_prepared_jobs_pin_new_source_and_stateful_sink():
    old, new = json.loads(OLD.read_text()), json.loads(NEW.read_text())
    assert new['schema'] == 'wrapper-p4c-new-prepared-jobs/v1'
    assert new['foundation'] == 'eada47f9f781d7106d684d874c84904467898a15'
    assert new['frozen_comparison'] == old['frozen_comparison']
    assert new['tools'] == old['tools']
    for prior, case, is_vhdl in zip(old['cases'], new['cases'], (False, True), strict=True):
        pins = _PINS[is_vhdl]
        suffix = 'vhd' if is_vhdl else 'sv'
        before = case['canonical_input_sha256_before']
        assert before == case['canonical_input_sha256_after']
        assert before['source'] == pins['source']
        assert before['adapter'] == pins['adapter'] == prior['canonical_input_sha256_before']['adapter']
        assert before['config'] == prior['canonical_input_sha256_before']['config']
        assert before['source'] != prior['canonical_input_sha256_before']['source']
        assert case['wrapper_sha256'] == pins['candidate'] == prior['wrapper_sha256']
        assert [stage['argv'] for stage in case['public_validator']['stages']] == [
            stage['argv'] for stage in prior['public_validator']['stages']]
        assert [stage['returncode'] for stage in case['public_validator']['stages']] == (
            [0, 0, 0] if is_vhdl else [0, 0])
        assert case['public_validator']['result'] == pins['marker']
        effective = case['effective_job']
        assert effective['schema'] == 'wrapper-effective-job/v1'
        assert effective['stages'] == case['public_validator']['stages']
        assert effective['typed_connections'] == prior['effective_job']['typed_connections']
        assert effective['adapter_generics'] == prior['effective_job']['adapter_generics']
        assert effective['memory_images'] == []
        ordered = {item['path']: item['sha256'] for item in effective['ordered_compile_inputs']}
        assert ordered[f'{{WRAPPER_ROOT}}/core/fixtures/ahb_single_staged_tb.{suffix}'] == pins['bench']
        assert ordered[f'{{SOURCE_ROOT}}/core.{suffix}'] == pins['source']
        assert ordered[f'{{STAGE_DIR}}/fixture.{suffix}'] == pins['candidate']
        assert ordered[f'{{WRAPPER_ROOT}}/internal/ahblite_to_wishbone.{suffix}'] == pins['adapter']
        assert [item['path'] for item in effective['ordered_compile_inputs']] == [
            item['path'] for item in prior['effective_job']['ordered_compile_inputs']]


def test_stateful_vhdl_pair_changes_only_runtime_corrupt_input():
    case = json.loads(NEW.read_text())['cases'][1]
    pair = case['response_pair']
    assert [stage['returncode'] for stage in pair['compile_stages']] == [0, 0]
    inputs = pair['compile_input_sha256']
    assert inputs['{WRAPPER_ROOT}/internal/ahblite_to_wishbone.vhd'] == _PINS[True]['adapter']
    assert inputs['{SOURCE_ROOT}/core.vhd'] == _PINS[True]['source']
    assert inputs['{STAGE_DIR}/fixture.vhd'] == case['wrapper_sha256']
    assert inputs['{WRAPPER_ROOT}/tests/fixtures/p4c_ahb_stateful_response_tb.vhd'] == (
        hashlib.sha256((ROOT / 'tests/fixtures/p4c_ahb_stateful_response_tb.vhd').read_bytes()).hexdigest())
    positive, mutant = pair['variants']
    assert [positive['stage']['returncode'], mutant['stage']['returncode']] == [0, 1]
    assert positive['input_sha256_before'] == positive['input_sha256_after'] == (
        mutant['input_sha256_before']) == mutant['input_sha256_after'] == inputs
    for variant in (positive, mutant):
        output = variant['stage']['stdout'] + variant['stage']['stderr']
        assert response_events(output) == variant['events']
        assert variant['events']['request_samples'] == [
            {'role': role, 'sample': sample, 'addr': '00001040'}
            for role, samples in (('write', (1, 2, 3)), ('read', (1, 2)))
            for sample in samples]
    assert positive['events']['response']['value'] == '1122AA44'
    assert mutant['events']['response']['value'] == '1122AA45'
    assert positive['first_mismatch'] is None
    assert mutant['first_mismatch'] == {'event': 0, 'field': 'value',
                                        'expected': '1122AA44', 'observed': '1122AA45'}
    assert 'AHB_PUBLIC_VHDL_CORE_COMPLETED' in positive['stage']['stdout']
    assert 'AHB stored readback mismatch' in mutant['stage']['stdout']
    assert [x for x in positive['stage']['argv'] if not x.startswith('-gCORRUPT=')] == [
        x for x in mutant['stage']['argv'] if not x.startswith('-gCORRUPT=')]
    assert '-gCORRUPT=false' in positive['stage']['argv']
    assert '-gCORRUPT=true' in mutant['stage']['argv']


def test_pair_event_parser_rejects_missing_write_or_read_sample():
    text = '\n'.join(
        f'P4C_ACCEPT role={role} sample={sample} addr=00001040'
        for role, samples in (('write', (1, 2, 3)), ('read', (1, 2)))
        for sample in samples) + '\nP4C_RESPONSE role=read value=1122AA44\n'
    assert response_events(text)['response']['value'] == '1122AA44'
    with pytest.raises(RuntimeError, match='schedule changed'):
        response_events(text.replace('P4C_ACCEPT role=write sample=2 addr=00001040\n', ''))
    with pytest.raises(RuntimeError, match='response event count'):
        response_events(text + 'P4C_RESPONSE role=read value=1122AA44\n')

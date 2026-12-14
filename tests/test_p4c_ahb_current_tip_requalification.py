"""Replay the current-source P4-C AHB job receipt without launching HDL."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

from scripts.p4c_ahb_prepared_final_jobs import response_events


ROOT = Path(__file__).resolve().parents[1]
OLDER = ROOT / 'docs/p4c-ahb-prepared-final-jobs-2026-12-14.json'
CURRENT = ROOT / 'docs/p4c-ahb-prepared-current-tip-2026-12-14.json'


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def archived(commit: str, path: str) -> bytes:
    return subprocess.run(['git', 'show', f'{commit}:{path}'], cwd=ROOT,
                          capture_output=True, check=True).stdout


def test_current_prepared_jobs_change_only_selected_adapter_bytes():
    old = json.loads(OLDER.read_text())
    current = json.loads(CURRENT.read_text())
    assert current['schema'] == 'wrapper-p4c-new-prepared-jobs/v1'
    assert current['foundation'] == '5bd4c54963eea71f538fdada6e12a816b4804c64'
    assert current['frozen_comparison'] == old['frozen_comparison']
    assert current['tools'] == old['tools']
    for previous, selected in zip(old['cases'], current['cases'], strict=True):
        language = selected['language']
        suffix = 'vhd' if language == 'vhdl' else 'sv'
        assert selected['canonical_input_sha256_before'] == selected['canonical_input_sha256_after']
        before = selected['canonical_input_sha256_before']
        older = previous['canonical_input_sha256_before']
        assert before['source'] == older['source']
        assert before['config'] == older['config']
        assert before['adapter'] != older['adapter']
        assert before['adapter'] == sha(archived(current['foundation'],
            f'internal/ahblite_to_wishbone.{suffix}'))
        assert selected['wrapper_sha256'] == previous['wrapper_sha256']
        assert selected['binding'] == previous['binding']
        assert [s['argv'] for s in selected['public_validator']['stages']] == [
            s['argv'] for s in previous['public_validator']['stages']]
        assert [s['cwd'] for s in selected['public_validator']['stages']] == [
            s['cwd'] for s in previous['public_validator']['stages']]
        assert all(s['returncode'] == 0 for s in selected['public_validator']['stages'])
        assert selected['public_validator']['result'] == previous['public_validator']['result']
        effective = selected['effective_job']
        assert effective['schema'] == 'wrapper-effective-job/v1'
        assert effective['stages'] == selected['public_validator']['stages']
        assert [u['path'] for u in effective['ordered_compile_inputs']] == [
            u['path'] for u in previous['effective_job']['ordered_compile_inputs']]
        assert [u['sha256'] for u in effective['ordered_compile_inputs']
                if u['path'].endswith(f'ahblite_to_wishbone.{suffix}')] == [before['adapter']]
        assert effective['typed_connections'] == previous['effective_job']['typed_connections']
        assert effective['adapter_generics'] == previous['effective_job']['adapter_generics']
        assert effective['memory_images'] == []


def test_current_vhdl_pair_has_one_response_mismatch_on_same_final_identity():
    current = json.loads(CURRENT.read_text())
    selected = current['cases'][1]
    pair = selected['response_pair']
    assert [stage['returncode'] for stage in pair['compile_stages']] == [0, 0]
    assert pair['compile_input_sha256']['{WRAPPER_ROOT}/internal/ahblite_to_wishbone.vhd'] == (
        selected['canonical_input_sha256_before']['adapter'])
    assert pair['compile_input_sha256']['{STAGE_DIR}/fixture.vhd'] == selected['wrapper_sha256']
    positive, mutant = pair['variants']
    assert positive['input_sha256_before'] == positive['input_sha256_after'] == (
        mutant['input_sha256_before']) == mutant['input_sha256_after'] == (
        pair['compile_input_sha256'])
    assert [positive['stage']['returncode'], mutant['stage']['returncode']] == [0, 1]
    for variant in (positive, mutant):
        output = variant['stage']['stdout'] + variant['stage']['stderr']
        assert response_events(output) == variant['events']
    assert positive['events']['request_samples'] == mutant['events']['request_samples']
    assert positive['events']['response']['value'] == 'A5C31D72'
    assert mutant['events']['response']['value'] == 'A5C31D73'
    assert positive['first_mismatch'] is None
    assert mutant['first_mismatch'] == {'event': 0, 'field': 'value',
                                        'expected': 'A5C31D72', 'observed': 'A5C31D73'}
    assert 'AHB_PUBLIC_VHDL_CORE_COMPLETED' in positive['stage']['stdout']
    assert 'AHB read response mismatch' in mutant['stage']['stdout']
    positive_argv = positive['stage']['argv']
    mutant_argv = mutant['stage']['argv']
    assert [x for x in positive_argv if not x.startswith('-gCORRUPT=')] == [
        x for x in mutant_argv if not x.startswith('-gCORRUPT=')]
    assert '-gCORRUPT=false' in positive_argv and '-gCORRUPT=true' in mutant_argv

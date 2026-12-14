"""Saved real-core neutral generation command comparisons."""

import json
import hashlib
import re
import tempfile
from pathlib import Path

import pytest

from core.neutral_generation import (admit_neutral_ibex_overlay,
                                     admit_neutral_neorv32_generation)
from core.neutral_input import resolve_wrapper_inputs
from core.neutral_validation import plan_neutral_validation


ROOT = Path(__file__).resolve().parents[1]
RV = Path('/home/gabcro/Code/Processor_CI/RV-Bench')


def _load(name):
    return json.loads((ROOT / 'docs' / name).read_text())


def test_f03x_neutral_generated_job_matches_selected_typed_argv():
    new = _load('wrap02-f03x-neutral-generated-2026-12-14.json')
    old = _load('p4c-f03x-typed-route-compare-2026-12-10.json')['cases']['typed']
    assert new['validation'] == {
        'status': 'pass', 'stage': 'signature', 'signature_found': True,
        'smoke_only': True}
    assert new['promoted_wrapper']['sha256'] == old['wrapper_sha256']
    assert len(new['commands']) == len(old['calls']) == 3
    assert len(new['rtl']) == len(old['selected_sources']) == 9
    assert new['neutral_config']['sha256'] == '16c31912078f51c82bafa728cfe10bd177db36a34dd0b77b9992d78e64db0c10'
    for current, previous in zip(new['commands'], old['calls']):
        argv = []
        for token in current['argv']:
            token = re.sub(r'/var/tmp/wrapper-source-[^/]+/source', '{SOURCE_ROOT}', token)
            token = re.sub(r'/tmp/wrap02-f03x-cli-[^/]+/\.wrapper-candidate-[^/]+/neutral-build',
                           '{BUILD_DIR}', token)
            token = re.sub(r'/tmp/wrap02-f03x-cli-[^/]+/\.wrapper-candidate-[^/]+',
                           '{OUTPUT_DIR}', token)
            token = token.replace(str(ROOT) + '/internal',
                                  '/home/gabcro/orca/workspaces/processor_ci_wrapper/wrapper-p4c-f03x-final-job/internal')
            argv.append(token)
        assert current['returncode'] == previous['returncode'] == 0
        assert argv == previous['argv']


def test_ibex_neutral_generated_job_matches_selected_argv_and_source_order():
    new = _load('wrap02-ibex-neutral-generated-2026-12-14.json')
    old = _load('cfg02-wrapper-ibex-main-actual-job.json')
    assert new['validation'] == {
        'status': 'pass', 'stage': 'runtime', 'signature_found': True,
        'smoke_only': True}
    assert new['promoted_wrapper']['sha256'] == '7b2949d92a9ac19205d7c7cdadfd95b787eca1ed9796a3c0d447378661194627'
    assert new['promoted_wrapper']['sha256'] != old['overlay_sha256']
    assert len(new['commands']) == len(old['final_calls']) == 2
    source = str(RV / 'cores/ibex')
    assert [Path(item['path']).relative_to(source).as_posix()
            for item in new['rtl']] == old['selected_compile_sources']
    assert len(new['rtl']) == 65
    for current, previous in zip(new['commands'], old['final_calls']):
        argv = []
        for token in current['argv']:
            token = re.sub(r'/tmp/wrap02-ibex-cli-[^/]+/\.wrapper-candidate-[^/]+/neutral-build',
                           '{BUILD_DIR}', token)
            token = re.sub(r'/tmp/wrap02-ibex-cli-[^/]+/\.wrapper-candidate-[^/]+/ibex\.sv',
                           '{OUTPUT_DIR}/ibex.sv', token)
            token = re.sub(r'/tmp/wrap02-ibex-cli-[^/]+/\.wrapper-candidate-[^/]+',
                           '{OUTPUT_DIR}', token)
            token = token.replace(str(ROOT), '{WRAPPER_ROOT}').replace(source, '{SOURCE_ROOT}')
            argv.append(token)
        assert current['returncode'] == previous['returncode'] == 0
        assert argv == previous['argv']


def test_ibex_base_source_mutation_is_not_admitted():
    neutral = ROOT / 'tests/fixtures/wrap02_ibex_neutral/ibex.json'
    authored = json.loads(neutral.read_text())
    flat = json.loads((RV / 'config/cores/ibex.json').read_text())
    job, projection = resolve_wrapper_inputs(
        neutral, stage='validation', source_root=RV / 'cores/ibex',
        source_revision=authored['source_revision'], catalog=None,
        defaults={}, frontend='verilator', frontend_version='5.054')
    admit_neutral_ibex_overlay(job, projection, flat, authored)
    changed = json.loads(neutral.read_text())
    changed['source_sets']['files'][0] = 'rtl/changed.sv'
    try:
        admit_neutral_ibex_overlay(job, projection, flat, changed)
    except ValueError as exc:
        assert 'base/final source transition' in str(exc)
    else:
        raise AssertionError('changed authored base source was admitted')


def test_ibex_published_job_supplies_complete_validation_inputs():
    neutral = Path('/home/gabcro/Code/Processor_CI/processor_ci_discover/'
                   'published/core-config/wrapper/v1/ibex.json')
    authored = json.loads(neutral.read_text())
    flat = json.loads((RV / 'config/cores/ibex.json').read_text())
    selected = _load('cfg02-wrapper-ibex-main-actual-job.json')['selected_compile_sources']
    with tempfile.TemporaryDirectory() as directory:
        wrapper = Path(directory) / 'wrapper.sv'
        wrapper.write_text('module wrapper; endmodule\n')
        job, projection = resolve_wrapper_inputs(
            neutral, stage='wrapper_validation', source_root=RV / 'cores/ibex',
            source_revision=authored['source_revision'], catalog=None,
            defaults={}, frontend='verilator', frontend_version='5.054')
        assert job.raw['rtl_files'] == selected
        admit_neutral_ibex_overlay(job, projection, flat, authored)
        inputs, receipt = plan_neutral_validation(
            job, source_root=RV / 'cores/ibex', wrapper=wrapper)
        assert [Path(path).relative_to(RV / 'cores/ibex').as_posix()
                for path in inputs['rtl_file']] == selected
        assert len(inputs['include_dir']) == 6
        assert inputs['include_dir'][-1] == str((RV / 'cores/ibex').resolve())
        assert receipt['stage'] == 'wrapper_validation'
        incomplete = json.loads(neutral.read_text())
        incomplete['source_sets']['stages']['wrapper_validation'] = {}
        incomplete_path = Path(directory) / 'ibex.json'
        incomplete_path.write_text(json.dumps(incomplete))
        incomplete_job, incomplete_projection = resolve_wrapper_inputs(
            incomplete_path, stage='wrapper_validation', source_root=RV / 'cores/ibex',
            source_revision=authored['source_revision'], catalog=None,
            defaults={}, frontend='verilator', frontend_version='5.054')
        with pytest.raises(ValueError, match='base/final source transition'):
            admit_neutral_ibex_overlay(incomplete_job, incomplete_projection,
                                       flat, incomplete)


def test_ibex_published_final_job_matches_executed_flat_job():
    """Compare the newly published stage with the same-wrapper flat final job."""
    published = Path('/home/gabcro/Code/Processor_CI/processor_ci_discover/'
                     'published/core-config/wrapper/v1/ibex.json')
    actual = _load('cfg02-ibex-published-final-job-2026-12-14.json')
    flat = _load('cfg02-wrapper-ibex-main-actual-job.json')
    previous_neutral = _load('wrap02-ibex-neutral-executed-2026-12-14.json')['neutral_job']
    job = actual['neutral_job']
    assert hashlib.sha256(published.read_bytes()).hexdigest() == job['config']['sha256']
    assert actual['status'] == flat['result']['status'] == 'pass'
    assert actual['stage'] == flat['result']['stage'] == 'runtime'
    assert actual['signature_found'] and actual['smoke_only']
    assert job['stage'] == 'wrapper_validation'
    assert job['wrapper']['sha256'] == flat['overlay_sha256']
    assert job['source_revision'] == flat['source_revision']
    assert job['source_list_digest'] == previous_neutral['source_list_digest']
    for key in ('rtl', 'include_tree', 'include_dirs', 'program',
                'data_program', 'execution', 'applied_execution'):
        assert job[key] == previous_neutral[key], key
    source = str(RV / 'cores/ibex')
    assert [Path(item['path']).relative_to(source).as_posix()
            for item in job['rtl']] == flat['selected_compile_sources']
    assert len(job['rtl']) == 65 and len(job['include_dirs']) == 6
    assert len(job['commands']) == len(flat['final_calls']) == 2
    for current, previous in zip(job['commands'], flat['final_calls']):
        argv = []
        for token in current['argv']:
            token = re.sub(r'/tmp/processorci-validate-[^/]+', '{BUILD_DIR}', token)
            token = token.replace(str(ROOT / 'tests/fixtures/p1b_ibex_original_overlay.sv'),
                                  '{OUTPUT_DIR}/ibex.sv')
            token = token.replace(str(ROOT / 'tests/fixtures'), '{OUTPUT_DIR}')
            token = token.replace(str(ROOT), '{WRAPPER_ROOT}').replace(source, '{SOURCE_ROOT}')
            argv.append(token)
        assert current['returncode'] == previous['returncode'] == 0
        assert argv == previous['argv']


def test_neorv32_generated_neutral_job_matches_selected_ghdl_stages():
    new = _load('wrap02-neorv32-neutral-generated-2026-12-14.json')
    old = _load('p4c-neorv32-selected-effective-job-2026-12-12.json')
    assert new['validation'] == {
        'status': 'pass', 'stage': 'signature', 'signature_found': True,
        'smoke_only': True}
    assert new['neutral_config']['sha256'] == '24f06460eaf7af4569c30dc49aa0adfa5ac7c820eb1155276f179677f15169d6'
    assert new['promoted_wrapper']['sha256'] == old['wrapper_sha256']
    assert [entry['sha256'] for entry in new['rtl']] == [
        entry['sha256'] for entry in old['source_files']]
    assert len(new['commands']) == len(old['stages']) == 4

    def normalized(argv):
        result = []
        for token in argv:
            token = re.sub(r'/tmp/(?:\.wrapper-candidate-[^/]+/neutral-build|processorci-validate-[^/]+)',
                           '{BUILD}', token)
            token = re.sub(r'/tmp/\.wrapper-candidate-[^/]+/neorv32\.vhd',
                           '{WRAPPER}', token)
            token = token.replace('/tmp/wrapper-p4c-neorv32-selected-receipt/tests/fixtures/p4c_neorv32_selected_wrapper.vhd',
                                  '{WRAPPER}')
            token = token.replace(str(ROOT) + '/internal', '{INTERNAL}')
            token = token.replace('/tmp/wrapper-p4c-neorv32-selected-receipt/internal', '{INTERNAL}')
            result.append('ghdl' if token == '/usr/bin/ghdl' else token)
        return result

    for current, previous in zip(new['commands'], old['stages']):
        assert current['returncode'] == previous['returncode'] == 0
        assert normalized(current['argv']) == normalized(previous['argv'])


def test_neorv32_generated_neutral_job_rejects_library_drift():
    neutral = ROOT / 'tests/fixtures/wrap02_neorv32_neutral/neorv32.json'
    authored = json.loads(neutral.read_text())
    flat = json.loads((RV / 'config/cores/neorv32.json').read_text())
    job, projection = resolve_wrapper_inputs(
        neutral, stage='validation', source_root=RV / 'cores/neorv32',
        source_revision=authored['source_revision'], catalog=None,
        defaults={}, frontend='ghdl', frontend_version='5.0.1')
    admit_neutral_neorv32_generation(job, projection, flat)
    changed = dict(flat, work_library='work')
    try:
        admit_neutral_neorv32_generation(job, projection, changed)
    except ValueError as exc:
        assert 'library or frontend selection' in str(exc)
    else:
        raise AssertionError('changed flat work library was admitted')

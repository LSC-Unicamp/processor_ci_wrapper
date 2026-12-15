"""Materialize the accepted F03x prepared final-job receipt without HDL work.

The saved receipt records executed GHDL argv and outcome. Source digests are
reconstructed independently from the pinned source archive and patch; they
were not sampled by the compiler at read time.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import subprocess
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
BENCH = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
RECEIPT = ROOT / 'tests/fixtures/p4c_f03x_prepared_job_20261214.json'
FROZEN = ROOT / 'docs/legacy-wrapper-effective-input-baseline.json'
SOURCE = BENCH / 'cores/F03x'


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text())


def archived_blob(commit: str, path: str) -> bytes:
    return subprocess.run(['git', 'show', f'{commit}:{path}'], cwd=ROOT,
                          capture_output=True, check=True).stdout


def normalized_frozen(argv: list[str]) -> list[str]:
    substitutions = (
        (str(SOURCE), '{PREPARED_SOURCE_ROOT}'),
        (str(BENCH / 'overlay/F03x/wrappers/F03x.vhd'), '{CANDIDATE_DIR}/F03x.vhd'),
        ('/home/gabcro/orca/workspaces/processor_ci_wrapper/wrapper-foundation',
         '{WRAPPER_ROOT}'),
    )
    out = []
    for token in argv:
        for old, new in substitutions:
            token = token.replace(old, new)
        if token not in ('--latches', '-DPIPELINED_WISHBONE'):
            out.append(token)
    return out


def prepared_digests(receipt: dict, config: dict) -> dict[str, str]:
    revision = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=SOURCE,
                              capture_output=True, text=True, check=True).stdout.strip()
    if revision != receipt['source_revision']:
        raise ValueError('F03x source revision changed')
    archive = subprocess.run(['git', 'archive', '--format=tar', revision], cwd=SOURCE,
                             capture_output=True, check=True).stdout
    with TemporaryDirectory(prefix='p4c-f03x-manifest-') as directory:
        work = Path(directory)
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(work, filter='data')
        original = {name: digest((work / name).read_bytes())
                    for name in receipt['ordered_source_paths']}
        if original != receipt['reconstructed_unpatched_source_sha256']:
            raise ValueError('F03x archived source bytes changed')
        patch = BENCH / config['patch']
        if digest(patch.read_bytes()) != receipt['patch_sha256']:
            raise ValueError('F03x patch bytes changed')
        subprocess.run(['git', 'apply', str(patch)], cwd=work,
                       capture_output=True, check=True)
        prepared = {name: digest((work / name).read_bytes())
                    for name in receipt['ordered_source_paths']}
        if prepared != receipt['reconstructed_prepared_source_sha256']:
            raise ValueError('F03x prepared source bytes changed')
        return prepared


def build_manifest() -> dict:
    receipt = read_json(RECEIPT)
    frozen_document = read_json(FROZEN)
    frozen = frozen_document['configs']['F03x']
    config_path = BENCH / 'config/cores/F03x.json'
    config = read_json(config_path)
    if (receipt['schema'] != 'p4c-prepared-effective-job-v1' or
            digest(FROZEN.read_bytes()) != receipt['frozen_baseline_sha256'] or
            frozen['commands_executed'] is not False or
            receipt['config_sha256'] != frozen['config_sha256'] or
            digest(config_path.read_bytes()) != receipt['config_sha256'] or
            receipt['ordered_source_paths'] != frozen['wrapper_selected_rtl'] or
            digest((BENCH / 'overlay/F03x/wrappers/F03x.vhd').read_bytes()) !=
            receipt['wrapper_sha256']):
        raise ValueError('F03x receipt or frozen input identity changed')
    if digest(archived_blob(receipt['foundation'], 'main.py')) != receipt['main_py_sha256']:
        raise ValueError('Recorded F03x main.py bytes changed')
    prepared = prepared_digests(receipt, config)
    calls = receipt['calls']
    if len(calls) != len(frozen['commands_normalized']) or len(calls) != 3:
        raise ValueError('F03x stage count changed')
    for executed, captured in zip(calls, frozen['commands_normalized'], strict=True):
        if (executed['argv'] != normalized_frozen(captured) or
                executed['cwd'] != '{BUILD_DIR}' or executed['returncode'] != 0):
            raise ValueError('F03x executed argv differs from reviewed comparison')
    if ([call['argv'][1] for call in calls] != ['-i', '-m', '-r'] or
            receipt['status'] != 'pass' or receipt['stage'] != 'signature' or
            receipt['smoke_only'] is not True or
            receipt['harness_has_dual_memory_ports'] is not True or
            receipt['harness_forwards_pipelined_true'] is not True or
            receipt['effective_vhdl_generic_map'] != {'PIPELINED_WISHBONE': True}):
        raise ValueError('F03x executed outcome changed')

    memory = archived_blob(receipt['foundation'], 'internal/memory.vhd')
    memory_image = archived_blob(receipt['foundation'], 'internal/memory.hex')
    if digest(memory_image) != receipt['memory_image_sha256']:
        raise ValueError('F03x memory image bytes changed')
    # The accepted validator uses its default 4000 cycles and VHDL-2008.
    tb_template = archived_blob(receipt['foundation'], 'internal/verification_tb.vhd')
    tb = tb_template.replace(b'if cycle_count > 2000 then',
                             b'if cycle_count > 4000 then')
    if tb == tb_template:
        raise ValueError('F03x testbench timeout token missing')

    source_tokens = [f'{{PREPARED_SOURCE_ROOT}}/{name}'
                     for name in receipt['ordered_source_paths']]
    compile_units = calls[0]['argv'][-13:]
    expected_units = [*source_tokens, '{CANDIDATE_DIR}/F03x.vhd',
                      '{WRAPPER_ROOT}/internal/memory.vhd',
                      '{BUILD_DIR}/verification_top.vhd',
                      '{BUILD_DIR}/verification_tb.vhd']
    if compile_units != expected_units:
        raise ValueError('F03x final compile unit order changed')
    units = [
        {'path': token, 'library': 'work', 'sha256': prepared[name],
         'digest_evidence': 'reconstructed_from_pinned_archive_and_patch'}
        for token, name in zip(source_tokens, receipt['ordered_source_paths'], strict=True)
    ]
    units.extend([
        {'path': expected_units[-4], 'library': 'work',
         'sha256': receipt['wrapper_sha256'], 'digest_evidence': 'selected_candidate_receipt'},
        {'path': expected_units[-3], 'library': 'work', 'sha256': digest(memory),
         'digest_evidence': 'archived_wrapper_blob'},
        {'path': expected_units[-2], 'library': 'work',
         'sha256': receipt['harness_sha256'], 'digest_evidence': 'rendered_harness_receipt'},
        {'path': expected_units[-1], 'library': 'work', 'sha256': digest(tb),
         'digest_evidence': 'reconstructed_from_archived_validator_and_template'},
    ])
    changed = [name for name in receipt['ordered_source_paths']
               if receipt['reconstructed_unpatched_source_sha256'][name] != prepared[name]]
    return {
        'schema': 'wrapper-effective-job/v1',
        'job_id': 'F03x-main-prepared-ghdl-e58a690-20261214',
        'evidence_boundary': 'saved executed main.build_wrapper final GHDL job',
        'receipt': {'path': str(RECEIPT.relative_to(ROOT)),
                    'sha256': digest(RECEIPT.read_bytes()),
                    'foundation': receipt['foundation']},
        'selected_inputs': {
            'config_sha256': receipt['config_sha256'],
            'source_revision': receipt['source_revision'],
            'patch_sha256': receipt['patch_sha256'],
            'main_py_sha256': receipt['main_py_sha256'],
            'ordered_rtl_and_libraries': units,
            'wrapper_sha256': receipt['wrapper_sha256'],
            'binding_mode': 'pinned_overlay',
            'typed_response_connection_receipt': None,
            'memory_images': [
                {'role': 'core', 'path': '{WRAPPER_ROOT}/internal/memory.hex',
                 'sha256': receipt['memory_image_sha256'],
                 'digest_evidence': 'archived_wrapper_blob'},
                {'role': 'data', 'path': None, 'sha256': None,
                 'selection': 'second_memory_with_empty_image',
                 'selection_evidence': 'validator_default_and_receipt_dual_harness_flag'},
            ],
        },
        'effective_tool': {'name': 'ghdl', 'resolved_binary': '/usr/bin/ghdl',
                           'binary_sha256': receipt['ghdl_binary_sha256'],
                           'version': receipt['tool']},
        'effective_flags': {'vhdl_standard': '08', 'library': 'work',
                            'compiler': receipt['effective_extra_flags'],
                            'macros': receipt['effective_simulation_extra_flags'],
                            'wrapper_generics': receipt['effective_vhdl_generic_map']},
        'stages': [{'operation': operation, 'argv': call['argv'], 'cwd': call['cwd'],
                    'returncode': call['returncode']}
                   for operation, call in zip(('import', 'elaborate', 'run'), calls, strict=True)],
        'outcome': {'status': receipt['status'], 'stage': receipt['stage'],
                    'signature_found': receipt['signature_found'],
                    'smoke_only': receipt['smoke_only'],
                    'response_oracle': None},
        'frozen_comparison': {
            'reference': str(FROZEN.relative_to(ROOT)),
            'reference_sha256': receipt['frozen_baseline_sha256'],
            'reference_execution': 'captured_only_not_executed',
            'argv_relation': 'equal_after_path_normalization_and_two_reviewed_token_removals',
            'removed_tokens': ['--latches', '-DPIPELINED_WISHBONE'],
            'path_changes': ['private_prepared_source_copy', 'staged_wrapper_candidate',
                             'wrapper_checkout_relocation'],
            'prepared_source_changes': changed,
            'old_memory_vhdl_sha256': digest(archived_blob(frozen_document['wrapper_commit'],
                                                           'internal/memory.vhd')),
            'historical_final_job_equality': 'unavailable',
        },
        'limitations': [
            'captured frozen API commands were not executed or prepared final jobs',
            'compiled source digests are archive-and-patch reconstruction, not tool-read samples',
            'testbench digest is reconstructed, not recorded by the executed receipt',
            'selected pinned overlay has no typed response-connection receipt',
            'signature smoke has no positive/negative response oracle',
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    manifest = build_manifest()
    args.output.write_text(json.dumps(manifest, indent=2) + '\n')


if __name__ == '__main__':
    main()

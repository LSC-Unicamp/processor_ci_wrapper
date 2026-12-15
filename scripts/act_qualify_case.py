"""Opt-in public saved ACT per-case qualification; existing commands are unchanged."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from act_isw_case_oracle import assess as assess_isw
from scripts.qualification.oracles.act_isw_sail_body import compare_body as compare_isw_body
from scripts.qualification.oracles.act_wait_schedule import parse_wait_samples, verify_wait_samples
from scripts.qualification.oracles.act_seeded_compare import compare_seeded, data_without_tick
from scripts.qualification.oracles.act_t02_fetch_oracle import verify_fetch_retire
from scripts.qualification.oracles.act_subword_oracle import compare_subword_loads, parse_retload
from scripts.qualification.oracles.act_t04_saved_oracle import (compare_body_loads, compare_all_load_results,
                                      compare_final_gpr, parse_body_loads)
from scripts.qualification.oracles.act_t05_cv_trap_context import compare_trap_context
import cv32e40s_act_breadth as act_runner
from scripts.qualification.oracles.act_t05_sail_store_plan import (compare_saved, elf_load_segments,
                                          parse_trace)
from act_execution_oracle_audit import selected_signature_write_bytes
from cv32e40s_act_breadth import (compare_reference_image,
                                       compare_retired_writes, preflight as act_preflight,
                                       SUBWORD_MANIFEST, SUBWORD_SHA256)
from cv32e40s_act_breadth import passive as act_passive
from scripts.qualification.support.act_memory_map import replay_data_writes
from t06_sail_body_oracle import image_from_package
from t06_sail_body_oracle import assess as assess_t06


ROOT = Path(__file__).resolve().parents[1]
T04_RECEIPTS = {
    'I-lw-00': ('ad87ecf6659facf6dc2621317a9e96cb698bd752778497edb83b7e7ad8287c89',
                '1c4d36597e16d5ac90e9bd56ae7d7ac03ee79949a989b39d9da2c683e957a636'),
    'I-lb-00': ('d4d61986836a19f0e960079567041ac14a317531120bff0fe3ef4e602247f222',
                '589a25d0c25eaf1fa955a844e93da8374da6fa3d6b4facf3b386f7bccd56e031'),
    'I-lbu-00': ('d8ba918fa230e9283905a5cc75b1369d717a4f55d2fa1924c408f2e4ea7d2b1e',
                 'ebdb2d9c0eb71e6aecedef3a1d7573e3276a1435654b78ff28f1a9bb23c9e442'),
    'I-lh-00': ('92576f362c497e10a285d629924281a6327811d8013e42dfa141d2bad1d4e688',
                '1f83e0617bce7d76acb366985745af242db8065ea997d5927be596a949d06350'),
    'I-lhu-00': ('7cd88a92114b1b4cd9e7534f132ae1be720c98a2e2150617b4038f1a9fd0792d',
                 'cd761673c35e0942a9f04002367505f63560f902c3fd27e92253f78b8d08d244'),
}
T04_SAIL_PLAN_SHA256 = 'c40e5a8171e97aee9e6bb93a3a3081760c0ad506342f45df9839ee86fa17a3d3'
SELECTED = ('I-sw-00', 'I-sb-00', 'I-sh-00', 'I-beq-00', 'I-jal-00', 'I-jalr-00',
            *T04_RECEIPTS)
DEFAULT_TESTS_ROOT = Path('/home/gabcro/Code/Processor_CI/processor_ci_tests')
DEFAULT_BENCH_ROOT = Path('/tmp/rv-bench-p1c-act-breadth')
LIVE_ISW_REFERENCE = 'p1c-act-I-sw-00-seeded-baseline-a-2026-12-13.json.gz'
LIVE_ISW_REFERENCE_SHA256 = 'dbd38778d81c20facf48c627795bcd2addd7fca25f1240db2fbdacecb17516bd'
RUNNER_SHA256 = '070e5be02da2c195806fa150348d1518aa0c1a90a492536874a108acd495972f'
WAIT_PROFILES = ('fixed1', 'fixed2', 'fixed5', 'seeded', 'seeded_alt')
T05_PLAN_SHA256 = '5ddefbc4fe5ee5a1fcc9f5e2d96d53df6c36f71c87bc4cfabf865fc9a91b06d3'
T05_RECEIPT_SHA256 = {
    'I-sb-00': '7b78be18a9edd5ae4bde509c290c863d0d5e1ca60e90bdbace44562d9fd0bb8d',
    'I-sh-00': '3f1d498a3f9041be30f9ee661b27cf378ef1f0bf45cc4e056d6476cb67151ae3',
}
T05_RAW_STATUS = {'I-sb-00': 'captured_nonpass', 'I-sh-00': 'captured_completion'}
T05_ASSEMBLY_SHA256 = {
    'I-sb-00': 'a1aeac7c1ff2f3d09dcfd65ce0e8c694b598c119f707431b3f960c3f58e596f4',
    'I-sh-00': 'f054afc5b51d57b670f3989a1c6054b9c0de4f5c66ff38cbfa7dfd02303e5506',
}
SAIL_TOOL = Path('/home/gabcro/.local/processorci-sail-0.13.1/bin/sail_riscv_sim')


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _outcome(name: str, status: str, reason: str, *, receipt_sha256: str | None = None,
             oracle: dict | None = None, stages: list[dict] | None = None) -> dict:
    return {'schema': 'p1c-act-per-case-qualification/v1', 'case': name,
            'status_level': status, 'legacy_signature_status': 'smoke_only',
            'reason': reason, 'receipt_sha256': receipt_sha256,
            'raw_capture_status': oracle.get('raw_capture_status') if oracle else None,
            'stages': stages or [], 'oracle': oracle,
            'first_failure': (None if status == 'directed' else
                              (oracle.get('first_mismatch') if oracle is not None else None)
                              or {'path': 'qualification', 'reason': reason})}


def _stages(receipt: dict) -> list[dict]:
    commands = receipt.get('commands')
    if (not isinstance(commands, list) or len(commands) != 2
            or any(not isinstance(row, dict) or type(row.get('returncode')) is not int
                   or not isinstance(row.get('argv'), list)
                   or not all(isinstance(token, str) for token in row['argv'])
                   for row in commands)):
        raise ValueError('expected one compiler and one run command in the same receipt')
    return [{'stage': stage, 'returncode': row['returncode'],
             'argv': row['argv'], 'stdout_sha256': row.get('stdout_sha256'),
             'stderr_sha256': row.get('stderr_sha256')}
            for stage, row in zip(('compile', 'run'), commands)]


def _t05_failure(name: str, raw_status: str | None, path: str, reason: object) -> dict:
    return {'schema': 'p1c-act-t05-saved-result/v1', 'status': 'failed', 'case': name,
            'raw_capture_status': raw_status,
            'first_mismatch': {'path': path, 'reason': str(reason)}}


def _assess_t05(name: str, receipt: dict, receipt_bytes: bytes, manifest: dict,
                package_bytes: bytes, assembly_bytes: bytes, sail_bytes: bytes, tests_root: Path,
                source_root: Path, *, generated_here: bool = False) -> dict:
    raw_status = receipt.get('status')
    if _sha(assembly_bytes) != T05_ASSEMBLY_SHA256[name]:
        return _t05_failure(name, raw_status, 'inputs.assembly', 'ACT assembly source changed')
    plan_path = source_root / 'tests/fixtures/p1c_act_t05_sail_store_plans.json'
    if _sha(plan_path.read_bytes()) != T05_PLAN_SHA256:
        return _t05_failure(name, raw_status, 'plan.sha256', 'Sail plan changed')
    fixture = json.loads(plan_path.read_bytes())
    if fixture.get('schema') != 'p1c-act-t05-sail-store-plan/v1':
        return _t05_failure(name, raw_status, 'plan.schema', 'Sail plan schema changed')
    plan = fixture['cases'][name]
    base = tests_root / 'build/act4-cv32e40s'
    elf = base / f'upstream_work/processorci-cv32e40s-rv32imc/elfs/rv32i/I/{name}.elf'
    objdump = Path(str(elf) + '.objdump')
    pins = {'elf_sha256': elf, 'objdump_sha256': objdump,
            'sail_sha256': SAIL_TOOL, 'config_sha256': base / 'dut_config/sail.json'}
    for key, path in pins.items():
        if _sha(path.read_bytes()) != plan['pins'][key]:
            return _t05_failure(name, raw_status, f'inputs.{key}', 'selected reference changed')
    trace = gzip.decompress((source_root / 'tests/fixtures' /
        f'p1c_act_t05_{name}_sail_trace.txt.gz').read_bytes())
    if _sha(trace) != plan['pins']['trace_sha256']:
        return _t05_failure(name, raw_status, 'inputs.trace', 'independent Sail trace changed')
    if parse_trace(trace.decode(), objdump.read_text()) != {
            key: value for key, value in plan.items() if key != 'pins'}:
        return _t05_failure(name, raw_status, 'plan.trace', 'compact Sail plan differs from raw trace')
    package = json.loads(package_bytes)
    if (package.get('test_id') != name or
            elf_load_segments(elf.read_bytes()) != [
                (segment['address'], bytes.fromhex(segment['hex']))
                for segment in package['segments']]):
        return _t05_failure(name, raw_status, 'package.elf', 'ELF LOAD bytes differ from ACT package')
    case = manifest['cases'][name]
    image = image_from_package(package)
    if (case['gate'] != 'T05' or case['package_sha256'] != _sha(package_bytes)
            or case['image_sha256'] != _sha(image)
            or case['sail_signature_sha256'] != _sha(sail_bytes)
            or receipt.get('schema') != 'p1c-cv32e40s-act-breadth-run/v1'
            or receipt.get('manifest_sha256') != _sha((source_root /
                'docs/p1c-act-breadth-manifest-2026-12-13.json').read_bytes())
            or receipt.get('package_sha256') != _sha(package_bytes)
            or receipt.get('image_sha256') != _sha(image)
            or receipt.get('gate') != 'T05'
            or receipt.get('source_pins', {}).get('reference_wrapper_sha256') !=
                manifest['wrapper_sha256']
            or receipt['source_pins'].get('core_revision') != manifest['core_revision']):
        return _t05_failure(name, raw_status, 'receipt.identity', 'source or case identity differs')
    if ((not generated_here and raw_status != T05_RAW_STATUS[name])
            or (generated_here and raw_status not in ('captured_completion', 'captured_nonpass'))
            or receipt.get('validator_status') != 'pass'
            or any(command.get('returncode') != 0 for command in receipt['commands'])):
        return _t05_failure(name, raw_status, 'receipt.execution', 'raw run status differs')
    if name == 'I-sb-00' and raw_status == 'captured_nonpass':
        prior = receipt.get('retired_write_comparison', {}).get('first_mismatch')
        if not isinstance(prior, dict) or prior.get('index') != 101:
            return _t05_failure(name, raw_status, 'receipt.historical_mismatch',
                                'original comparator mismatch must remain visible')
    ordered = compare_saved(plan, receipt)
    if ordered['first_mismatch'] is not None:
        return _t05_failure(name, raw_status, 'receipt.sail_store_plan', ordered['first_mismatch'])
    trap = compare_trap_context(receipt, plan, elf_load_segments(elf.read_bytes()))
    if trap['first_mismatch'] is not None:
        return _t05_failure(name, raw_status, 'receipt.trap_context', trap['first_mismatch'])
    reference = [int(word, 16) for word in sail_bytes.decode().splitlines()]
    if len(reference) != (case['signature_end'] - case['signature_start']) // 4:
        return _t05_failure(name, raw_status, 'inputs.sail_signature', 'signature range differs')
    edges = receipt['response_edges']
    selected = selected_signature_write_bytes(edges['data'], case['signature_start'], reference)
    if selected['first_mismatch'] is not None or selected['selected_write_bytes'] == 0:
        return _t05_failure(name, raw_status, 'receipt.selected_signature_bytes',
                            selected['first_mismatch'] or 'no signature bytes written')
    comparison = compare_reference_image(image, edges, case['signature_start'], reference)
    for key in ('first_invalid', 'first_response_mismatch', 'first_signature_mismatch'):
        if comparison[key] is not None:
            return _t05_failure(name, raw_status, f'receipt.{key}', comparison[key])
    final = receipt['final_written_words']
    touched = {edge['address'] & ~3 for edge in edges['data']
               if edge['write'] and edge['address'] < 524288}
    if len(final) != len(touched) or {row['address'] for row in final} != touched:
        return _t05_failure(name, raw_status, 'receipt.final_written_words',
                            'touched RAM word set differs')
    replay = replay_data_writes(image, edges['data'], final)
    if replay['first_invalid'] is not None or replay['first_final_mismatch'] is not None:
        return _t05_failure(name, raw_status, 'receipt.final_written_words',
                            replay['first_invalid'] or replay['first_final_mismatch'])
    if (receipt['terminal_bound_snapshot']['tohost_word'] != '00000001' or
            len([edge for edge in edges['data'] if edge['write'] and
                 edge['address'] == case['tohost'] and edge['mask'] == 15 and
                 edge['wdata'] == 1]) != 1):
        return _t05_failure(name, raw_status, 'receipt.tohost', 'terminal state differs')
    if not generated_here and _sha(receipt_bytes) != T05_RECEIPT_SHA256[name]:
        return _t05_failure(name, raw_status, 'receipt.sha256', 'saved raw receipt changed')
    return {'schema': 'p1c-act-t05-saved-result/v1', 'status': 'directed_saved',
            'first_mismatch': None, 'raw_capture_status': raw_status,
            'body_stores': ordered['body_stores'],
            'trap_stores': len(trap['trap_stores']),
            'selected_signature_write_bytes': selected['selected_write_bytes'],
            'signature_words': len(reference),
            'data_responses': len(edges['data']), 'core_responses': len(edges['core'])}


def _assess_t04(name: str, receipt: dict, receipt_bytes: bytes, source_root: Path,
                tests_root: Path, bench_root: Path, *, generated_here: bool = False,
                stdout_path: Path | None = None) -> dict:
    """Recheck one exact saved subword capture against source and raw load rows."""
    def fail(path: str, reason: str) -> dict:
        return {'status': 'failed', 'raw_capture_status': receipt.get('status'),
                'first_mismatch': {'path': path, 'reason': reason}}

    expected_receipt, expected_stdout = T04_RECEIPTS[name]
    if not generated_here and _sha(receipt_bytes) != expected_receipt:
        return fail('receipt.sha256', 'saved subword receipt changed')
    profile = 'corrected-map' if name == 'I-lw-00' else 'subword'
    stdout = (stdout_path if generated_here else source_root / 'docs' /
              f'p1c-act-{name}-{profile}-2026-12-13.json.stdout.gz')
    if stdout is None:
        return fail('receipt.stdout', 'same-run stdout missing')
    raw_bytes = stdout.read_bytes()
    if not generated_here and _sha(raw_bytes) != expected_stdout:
        return fail('receipt.stdout_sha256', 'saved raw stdout changed')
    raw = gzip.decompress(raw_bytes).decode()
    if _sha(raw.encode()) != receipt.get('stdout_sha256'):
        return fail('receipt.stdout', 'receipt and raw stdout differ')
    if _sha(SUBWORD_MANIFEST.read_bytes()) != SUBWORD_SHA256:
        return fail('source.subword_manifest', 'selected load manifest changed')
    plan_path = source_root / 'tests/fixtures/p1c_act_t04_sail_body_plans.json'
    if _sha(plan_path.read_bytes()) != T04_SAIL_PLAN_SHA256:
        return fail('source.sail_plan', 'independent Sail plan changed')
    fixture = json.loads(plan_path.read_bytes())
    if fixture.get('schema') != 'p1c-act-t04-sail-body-plan/v1' or set(fixture['cases']) != set(T04_RECEIPTS):
        return fail('source.sail_plan', 'Sail plan cases changed')
    plan = fixture['cases'][name]
    base = tests_root / 'build/act4-cv32e40s'
    elf = base / f'upstream_work/processorci-cv32e40s-rv32imc/elfs/rv32i/I/{name}.elf'
    objdump = Path(str(elf) + '.objdump')
    for key, path in {'elf_sha256': elf, 'objdump_sha256': objdump,
                      'sail_sha256': SAIL_TOOL,
                      'config_sha256': base / 'dut_config/sail.json'}.items():
        if _sha(path.read_bytes()) != plan['pins'][key]:
            return fail(f'source.{key}', 'independent reference input changed')
    trace = gzip.decompress((source_root / 'tests/fixtures' /
        f'p1c_act_t04_{name}_sail_trace.txt.gz').read_bytes())
    if _sha(trace) != plan['pins']['trace_sha256']:
        return fail('source.sail_trace', 'independent Sail trace changed')
    if (parse_body_loads(trace.decode(), objdump.read_text()) != plan['loads']
            or parse_trace(trace.decode(), objdump.read_text()) != plan['stores']):
        return fail('source.sail_plan', 'plan differs from raw Sail trace')
    package = json.loads((tests_root / f'build/act4-cv32e40s/packages/{name}.json').read_bytes())
    if elf_load_segments(elf.read_bytes()) != [
            (row['address'], bytes.fromhex(row['hex'])) for row in package['segments']]:
        return fail('source.elf_package', 'ELF LOAD bytes differ from ACT package')
    _, cases, *_ = act_preflight(bench_root, subword_loads=True)
    item = cases[name]
    if (receipt.get('schema') != 'p1c-cv32e40s-act-breadth-run/v1'
            or receipt.get('case') != name or receipt.get('gate') != 'T04'
            or (name != 'I-lw-00' and receipt.get('subword_manifest_sha256') != SUBWORD_SHA256)
            or receipt.get('package_sha256') != item['package_sha256']
            or receipt.get('image_sha256') != item['image_sha256']
            or receipt.get('sail_signature_sha256') != item['sail_signature_sha256']
            or receipt.get('tohost_address') != item['tohost']
            or receipt.get('validator_status') != 'pass'
            or any(command['returncode'] != 0 for command in receipt['commands'])):
        return fail('receipt.identity', 'selected source or case identity differs')
    expected_status = 'captured_nonpass' if name == 'I-lb-00' else 'captured_completion'
    if (not generated_here and receipt.get('status') != expected_status) or (
            generated_here and receipt.get('status') not in ('captured_completion', 'captured_nonpass')):
        return fail('receipt.raw_status', 'historical raw status differs')
    load = (compare_all_load_results(receipt['retired'], receipt['response_edges']['data'])
            if name == 'I-lw-00' else
            compare_subword_loads(receipt['retired'], parse_retload(raw),
                                  receipt['response_edges']['data']))
    if load['first_mismatch'] is not None:
        return fail('receipt.subword_loads', str(load['first_mismatch']))
    body = compare_body_loads(plan['loads'], receipt)
    if body['first_mismatch'] is not None:
        return fail('receipt.sail_body_loads', str(body['first_mismatch']))
    stores = compare_saved(plan['stores'], receipt)
    if stores['first_mismatch'] is not None:
        return fail('receipt.sail_stores', str(stores['first_mismatch']))
    trap = compare_trap_context(receipt, plan['stores'], elf_load_segments(elf.read_bytes()))
    if trap['first_mismatch'] is not None:
        return fail('receipt.sail_trap_context', str(trap['first_mismatch']))
    gpr = compare_final_gpr(receipt)
    if gpr['first_mismatch'] is not None:
        return fail('receipt.terminal_gpr', str(gpr['first_mismatch']))
    writes = compare_retired_writes(receipt['response_edges']['data'],
                                    receipt['retired_mem_writes'])
    if writes['first_mismatch'] is not None:
        return fail('receipt.retired_writes', str(writes['first_mismatch']))
    reference = compare_reference_image(item['image'], receipt['response_edges'],
                                        item['signature_start'], item['reference_words'])
    for key in ('first_invalid', 'first_response_mismatch', 'first_signature_mismatch'):
        if reference[key] is not None:
            return fail(f'receipt.{key}', str(reference[key]))
    replay = replay_data_writes(item['image'], receipt['response_edges']['data'],
                                receipt['final_written_words'])
    if replay['first_invalid'] is not None or replay['first_final_mismatch'] is not None:
        return fail('receipt.final_written_words',
                    str(replay['first_invalid'] or replay['first_final_mismatch']))
    if receipt['terminal_bound_snapshot']['tohost_word'] != '00000001':
        return fail('receipt.tohost', 'terminal state differs')
    return {'status': 'directed_saved', 'first_mismatch': None,
            'raw_capture_status': receipt['status'], 'load_result_replay': load,
            'independent_sail_body_loads': body, 'terminal_gpr': gpr,
            'retired_write_replay': writes, 'core_responses': len(receipt['response_edges']['core']),
            'data_responses': len(receipt['response_edges']['data']),
            'printer_bytes': replay['printer_count']}


def _normalized_commands(receipt: dict) -> list[dict]:
    rows = receipt['commands']
    if len(rows) != 2 or rows[0]['cwd'] != rows[1]['cwd']:
        raise ValueError('expected one shared build directory')
    work = str(Path(rows[0]['cwd']).parent)
    if not work.startswith(f'/tmp/p1c-act-{receipt["case"]}-'):
        raise ValueError('unexpected ACT build root')
    return [{'argv': [part.replace(work, '<WORK>') for part in row['argv']],
             'cwd': row['cwd'].replace(work, '<WORK>'),
             'timeout_seconds': row['timeout_seconds']}
            for row in rows]


def _live_isw_job_check(receipt: dict, source_root: Path) -> dict | None:
    """Compare selected inputs and exact job shape to an immutable accepted run."""
    reference_bytes = (source_root / 'docs' / LIVE_ISW_REFERENCE).read_bytes()
    if _sha(reference_bytes) != LIVE_ISW_REFERENCE_SHA256:
        return {'path': 'live.reference', 'reason': 'accepted job reference changed'}
    reference = json.loads(gzip.decompress(reference_bytes))
    for key in ('schema', 'case', 'gate', 'manifest_sha256', 'package_sha256',
                'image_sha256', 'sail_signature_sha256', 'source_pins',
                'private_top_sha256', 'private_cpp_sha256', 'private_wrapper_sha256',
                'wait_profile', 'diagnose_fixed2', 'private_obi_parity_control',
                'drain_tohost'):
        if receipt.get(key) != reference.get(key):
            return {'path': f'live.{key}', 'reason': 'selected job differs from accepted profile'}
    if _normalized_commands(receipt) != _normalized_commands(reference):
        return {'path': 'live.commands', 'reason': 'effective compile/run argv differs'}
    return None


def _candidate_job_check(name: str, receipt: dict, stdout_path: Path,
                         bench_root: Path, source_root: Path,
                         wait_profile: str | None) -> dict | None:
    """Reconstruct the pinned runner's selected harness and effective job."""
    def mismatch(path: str) -> dict:
        return {'path': path, 'reason': 'same-run selected job differs from pinned source contract'}

    if _sha((source_root / 'scripts/cv32e40s_act_breadth.py').read_bytes()) != RUNNER_SHA256:
        return mismatch('candidate.runner_source')
    subword = name in T04_RECEIPTS and name != 'I-lw-00'
    manifest, cases, base_top, base_cpp, baseline_tohost, files, _ = act_preflight(
        bench_root, subword_loads=subword)
    item = cases[name]
    delayed = name == 'I-sw-00' and wait_profile is not None
    if (receipt.get('schema') != 'p1c-cv32e40s-act-breadth-run/v1'
            or receipt.get('case') != name or receipt.get('gate') != item['gate']
            or receipt.get('manifest_sha256') != _sha(act_runner.MANIFEST.read_bytes())
            or receipt.get('package_sha256') != item['package_sha256']
            or receipt.get('image_sha256') != item['image_sha256']
            or receipt.get('sail_signature_sha256') != item['sail_signature_sha256']
            or receipt.get('source_pins') != act_passive.prior.PINS
            or receipt.get('subword_manifest_sha256') != (SUBWORD_SHA256 if subword else None)
            or receipt.get('wait_profile') != (wait_profile or 'legacy_zero_delay')
            or receipt.get('private_obi_parity_control') is not delayed
            or receipt.get('drain_tohost') is not delayed
            or receipt.get('diagnose_fixed2') is not False):
        return mismatch('candidate.identity')
    top = act_runner.observed_top(base_top, item['tohost'],
                                  capture_jalr=name == 'I-jalr-00',
                                  wait_profile=wait_profile, drain_tohost=delayed,
                                  capture_subword_loads=subword)
    cpp = act_runner.replace_once(base_cpp, f'top.addr == {baseline_tohost}',
                                  f'top.addr == {item["tohost"]}')
    cpp = act_passive.monitor_cpp_after_tohost(cpp, item['tohost'])
    if delayed:
        cpp = act_runner.terminal_cpp(cpp)
    wrapper = act_passive.prior.git(bench_root, 'show',
        f'{manifest["rv_bench_revision"]}:{act_passive.prior.OLD_PATH}')
    if delayed:
        wrapper = act_runner.corrected_private_wrapper(wrapper)
    if (receipt.get('private_top_sha256') != _sha(top.encode())
            or receipt.get('private_cpp_sha256') != _sha(cpp.encode())
            or receipt.get('private_wrapper_sha256') != _sha(wrapper)):
        return mismatch('candidate.private_harness')
    commands = _normalized_commands(receipt)
    compile_argv, run_argv = (row['argv'] for row in commands)
    if (commands[0]['timeout_seconds'] != 120 or commands[1]['timeout_seconds'] != 120
            or commands[0]['cwd'] != '<WORK>/build'
            or commands[1]['cwd'] != '<WORK>/build'
            or compile_argv[:1] != ['verilator']
            or compile_argv.count('verification_top') != 1
            or not all(filename in compile_argv for filename in files)
            or '<WORK>/cv32e40s.sv' not in compile_argv
            or run_argv != ['<WORK>/build/build/Vverification_top',
                            '+MEMORY_HEX=<WORK>/internal/memory.hex']):
        return mismatch('candidate.commands')
    if _sha(gzip.decompress(stdout_path.read_bytes())) != receipt.get('stdout_sha256'):
        return mismatch('candidate.stdout')
    return None


def qualify(name: str, receipt_path: Path, tests_root: Path = DEFAULT_TESTS_ROOT,
            source_root: Path = ROOT, *, _generated_here: bool = False,
            _same_run_stdout: Path | None = None,
            bench_root: Path = DEFAULT_BENCH_ROOT) -> dict:
    """Bind one receipt to one independently pinned case oracle and stage pair."""
    if name not in SELECTED:
        return _outcome(name, 'unsupported', 'no accepted public per-case oracle for this ACT case')
    try:
        receipt_bytes = receipt_path.read_bytes()
        receipt = json.loads(gzip.decompress(receipt_bytes))
        stages = _stages(receipt)
        if receipt.get('case') != name:
            return _outcome(name, 'failed', 'receipt case differs from selection',
                            receipt_sha256=_sha(receipt_bytes), stages=stages)
        if name in T04_RECEIPTS:
            oracle = _assess_t04(name, receipt, receipt_bytes, source_root,
                                 tests_root, bench_root, generated_here=_generated_here,
                                 stdout_path=_same_run_stdout)
            if oracle['status'] != 'directed_saved':
                return _outcome(name, 'failed', 'saved subword load oracle rejected the run',
                                receipt_sha256=_sha(receipt_bytes), oracle=oracle, stages=stages)
            return _outcome(name, 'directed', 'pinned subword load and final replay passed',
                            receipt_sha256=_sha(receipt_bytes), oracle=oracle, stages=stages)
        manifest_bytes = (source_root / 'docs/p1c-act-breadth-manifest-2026-12-13.json').read_bytes()
        manifest = json.loads(manifest_bytes)
        package = (tests_root / f'build/act4-cv32e40s/packages/{name}.json').read_bytes()
        assembly = (tests_root / f'third_party_repositories/riscv-arch-test/tests/rv32i/I/{name}.S').read_bytes()
        reference = tests_root / 'build/act4-cv32e40s/upstream_work/processorci-cv32e40s-rv32imc'
        sail = (reference / f'build/rv32i/I/{name}.sig').read_bytes()
        if name == 'I-sw-00':
            expectation = json.loads((source_root /
                'tests/fixtures/p1c_act_isw_per_case_expectation.json').read_bytes())
            if _generated_here:
                if _same_run_stdout is None:
                    mismatch = _live_isw_job_check(receipt, source_root)
                    if mismatch is not None:
                        return _outcome(name, 'failed', mismatch['reason'],
                                        receipt_sha256=_sha(receipt_bytes),
                                        oracle={'first_mismatch': mismatch}, stages=stages)
                # Only a receipt created by this invocation may replace this one
                # historical hash. All source, job, and independent oracle pins remain.
                expectation['sha256']['receipt'] = _sha(receipt_bytes)
            oracle = assess_isw(expectation, package, sail, assembly,
                                manifest_bytes, receipt_bytes, source_root)
            if oracle['status'] == 'directed_saved':
                compressed = (source_root /
                    'docs/p1c-act-I-sw-sail-body-trace-2026-12-13.gz').read_bytes()
                if _sha(compressed) != '09ae32255a8d50adcd7d4d12cacc69b91c8327bd78e81a0058b162b1d718f606':
                    return _outcome(name, 'failed', 'pinned independent Sail trace changed',
                                    receipt_sha256=_sha(receipt_bytes), oracle=oracle, stages=stages)
                trace = gzip.decompress(compressed)
                if _sha(trace) != 'ecd07488a26457aaa77509394c2613906ddd1be5073e120de22f7789a72bf752':
                    return _outcome(name, 'failed', 'raw independent Sail trace changed',
                                    receipt_sha256=_sha(receipt_bytes), oracle=oracle, stages=stages)
                body = compare_isw_body(receipt, trace.decode())
                oracle['independent_sail_body'] = body
                if body['first_mismatch'] is not None:
                    oracle['status'] = 'failed'
                    oracle['first_mismatch'] = {
                        'path': 'independent_sail_body',
                        'reason': body['first_mismatch']}
                    return _outcome(name, 'failed', 'independent Sail I-sw body differs',
                                    receipt_sha256=_sha(receipt_bytes), oracle=oracle, stages=stages)
        elif name in T05_RECEIPT_SHA256:
            oracle = _assess_t05(name, receipt, receipt_bytes, manifest,
                                 package, assembly, sail, tests_root, source_root,
                                 generated_here=_generated_here)
        else:
            fixture = json.loads(gzip.decompress((source_root /
                'tests/fixtures/p1c_t06_sail_body_pcs.json.gz').read_bytes()))
            if _generated_here:
                fixture['cases'][name]['receipt_sha256'] = _sha(receipt_bytes)
            objdump = (reference / f'elfs/rv32i/I/{name}.elf.objdump').read_bytes()
            elf = (reference / f'elfs/rv32i/I/{name}.elf').read_bytes()
            oracle = assess_t06(name, fixture, manifest, package, assembly,
                                objdump, elf, sail, receipt_bytes)
        if oracle['status'] != 'directed_saved':
            return _outcome(name, 'failed', 'case oracle rejected the saved run',
                            receipt_sha256=_sha(receipt_bytes), oracle=oracle, stages=stages)
        if any(stage['returncode'] != 0 for stage in stages):
            return _outcome(name, 'failed', 'compiler or run did not complete',
                            receipt_sha256=_sha(receipt_bytes), oracle=oracle, stages=stages)
        return _outcome(name, 'directed', 'pinned same-run ACT receipt and independent case oracle passed',
                        receipt_sha256=_sha(receipt_bytes), oracle=oracle, stages=stages)
    except (OSError, ValueError, TypeError, KeyError, IndexError) as error:
        return _outcome(name, 'failed', f'missing or malformed pinned evidence: {type(error).__name__}: {error}')


def run_live_isw(receipt_path: Path, *, bench_root: Path = DEFAULT_BENCH_ROOT,
                 tests_root: Path = DEFAULT_TESTS_ROOT, source_root: Path = ROOT) -> dict:
    """Capture once, then qualify only the receipt emitted by that capture."""
    argv = [sys.executable, str(source_root / 'scripts/cv32e40s_act_breadth.py'),
            '--bench-root', str(bench_root), '--case', 'I-sw-00',
            '--output', str(receipt_path), '--wait-profile', 'seeded',
            '--fix-obi-parity', '--drain-tohost']
    if receipt_path.exists() or receipt_path.with_suffix('.stdout.gz').exists():
        return _outcome('I-sw-00', 'failed', 'live capture output already exists')
    try:
        result = subprocess.run(argv, cwd=source_root, text=True,
                                capture_output=True, timeout=300, check=False)
        if not receipt_path.is_file():
            return _outcome('I-sw-00', 'failed',
                            f'capture produced no receipt (exit {result.returncode})')
        qualified = qualify('I-sw-00', receipt_path, tests_root, source_root,
                            _generated_here=True)
        qualified['capture'] = {'argv': argv, 'returncode': result.returncode,
                                'stdout_sha256': _sha(result.stdout.encode()),
                                'stderr_sha256': _sha(result.stderr.encode()),
                                'receipt_pinning': 'generated_in_this_invocation'}
        if result.returncode != 0 and qualified['status_level'] == 'directed':
            qualified['status_level'] = 'failed'
            qualified['reason'] = 'capture command exited nonzero'
            qualified['first_failure'] = {'path': 'capture.returncode',
                                          'reason': str(result.returncode)}
        return qualified
    except (OSError, subprocess.TimeoutExpired) as error:
        return _outcome('I-sw-00', 'failed', f'live capture unavailable: {type(error).__name__}: {error}')


def _run_candidate_capture(argv: list[str], source_root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(argv, cwd=source_root, text=True,
                          capture_output=True, timeout=300, check=False)


def run_candidate(name: str, receipt_path: Path, *, bench_root: Path = DEFAULT_BENCH_ROOT,
                  tests_root: Path = DEFAULT_TESTS_ROOT, source_root: Path = ROOT,
                  wait_profile: str | None = None) -> dict:
    """Run one selected pinned ACT job and assess its newly emitted receipt."""
    if name not in SELECTED or (wait_profile is not None and
                                (name != 'I-sw-00' or wait_profile not in WAIT_PROFILES)):
        return _outcome(name, 'unsupported', 'no selected new-candidate ACT profile')
    if name == 'I-sw-00' and wait_profile is None:
        return _outcome(name, 'unsupported', 'I-sw candidate requires selected wait profile')
    stdout_path = receipt_path.with_suffix('.stdout.gz')
    if receipt_path.exists() or stdout_path.exists():
        return _outcome(name, 'failed', 'candidate output already exists')
    if tests_root != DEFAULT_TESTS_ROOT:
        return _outcome(name, 'unsupported', 'candidate selects only the pinned ACT tests root')
    subword = name in T04_RECEIPTS and name != 'I-lw-00'
    delayed = name == 'I-sw-00'
    argv = [sys.executable, str(source_root / 'scripts/cv32e40s_act_breadth.py'),
            '--bench-root', str(bench_root), '--case', name, '--output', str(receipt_path)]
    if subword:
        argv.append('--subword-loads')
    if delayed:
        argv += ['--wait-profile', wait_profile, '--fix-obi-parity', '--drain-tohost']
    try:
        if _sha((source_root / 'scripts/cv32e40s_act_breadth.py').read_bytes()) != RUNNER_SHA256:
            return _outcome(name, 'failed', 'selected ACT runner source changed')
        act_preflight(bench_root, subword_loads=subword)
        capture = _run_candidate_capture(argv, source_root)
        if not receipt_path.is_file() or not stdout_path.is_file():
            return _outcome(name, 'failed',
                            f'capture produced incomplete evidence (exit {capture.returncode})')
        receipt = json.loads(gzip.decompress(receipt_path.read_bytes()))
        mismatch = _candidate_job_check(name, receipt, stdout_path, bench_root,
                                        source_root, wait_profile)
        if mismatch is not None:
            result = _outcome(name, 'failed', mismatch['reason'],
                              receipt_sha256=_sha(receipt_path.read_bytes()),
                              oracle={'first_mismatch': mismatch}, stages=_stages(receipt))
        else:
            result = qualify(name, receipt_path, tests_root, source_root,
                             _generated_here=True, _same_run_stdout=stdout_path,
                             bench_root=bench_root)
        if result['status_level'] == 'directed':
            raw = gzip.decompress(stdout_path.read_bytes()).decode()
            _, selected_cases, *_ = act_preflight(bench_root, subword_loads=subword)
            try:
                fetches, retired = verify_fetch_retire(raw, selected_cases[name]['image'])
                if (fetches != len(receipt['response_edges']['core']) or
                        retired != sum(not row['trap'] for row in receipt['retired'])):
                    raise ValueError('raw CORE/retirement counts differ from captured receipt')
                result['t02_fetch_retire'] = {'configured_boot_base': 0,
                                               'core_acks': fetches,
                                               'nontrap_retirements': retired}
            except ValueError as error:
                result['status_level'] = 'failed'
                result['reason'] = 'image-backed CORE ACK/retirement differs'
                result['first_failure'] = {'path': 'candidate.t02_fetch_retire',
                                           'reason': str(error)}
        if result['status_level'] == 'directed' and delayed:
            raw = gzip.decompress(stdout_path.read_bytes()).decode()
            wait = verify_wait_samples(parse_wait_samples(raw), wait_profile)
            if (wait != receipt.get('wait_schedule') or wait['first_mismatch'] is not None
                    or receipt.get('terminal_drain') != {'retired_marker_count': 1,
                                                          'timeout_marker_count': 0}
                    or any(wait['ports'][port]['grants'] !=
                           len(receipt['response_edges'][key])
                           for port, key in (('C', 'core'), ('D', 'data')))):
                result['status_level'] = 'failed'
                result['reason'] = 'selected wait schedule or grants differ'
                result['first_failure'] = {'path': 'candidate.wait_schedule',
                                           'reason': str(wait['first_mismatch'])}
            else:
                result['wait_schedule'] = wait
                baseline_path = source_root / 'docs' / LIVE_ISW_REFERENCE
                if _sha(baseline_path.read_bytes()) != LIVE_ISW_REFERENCE_SHA256:
                    raise ValueError('wait baseline receipt changed')
                baseline = json.loads(gzip.decompress(baseline_path.read_bytes()))
                fields = ('retired', 'retired_mem_writes', 'final_written_words',
                          'architectural_gpr_32', 'terminal_bound_snapshot')
                equal = {field: receipt[field] == baseline[field] for field in fields}
                equal['data_bus_without_tick'] = (
                    data_without_tick(receipt) == data_without_tick(baseline))
                equal['printer_bytes'] = (receipt['memory_replay']['printer_bytes'] ==
                                          baseline['memory_replay']['printer_bytes'])
                result['architectural_comparison'] = equal
                if not all(equal.values()):
                    result['status_level'] = 'failed'
                    result['reason'] = 'wait-profile architecture differs from pinned baseline'
                    result['first_failure'] = {'path': 'candidate.architectural_comparison',
                                               'reason': str(equal)}
                if wait_profile in ('seeded', 'seeded_alt'):
                    baseline_stdout_bytes = (source_root / 'docs' /
                        'p1c-act-I-sw-00-seeded-baseline-a-2026-12-13.json.stdout.gz').read_bytes()
                    if _sha(baseline_stdout_bytes) != (
                            '1614f454f4a7a806694ff848e39add3dff89fe80230f3c83ed5524f4df2de0f0'):
                        raise ValueError('seeded baseline stdout changed')
                    baseline_raw = gzip.decompress(baseline_stdout_bytes).decode()
                    seeded = compare_seeded(baseline, receipt, baseline_raw, raw,
                                            same_seed=wait_profile == 'seeded')
                    if not seeded['passed'] and result['status_level'] == 'directed':
                        result['status_level'] = 'failed'
                        result['reason'] = 'seeded architecture or timing differs'
                        result['first_failure'] = {'path': 'candidate.seeded_comparison',
                                                   'reason': str(seeded['comparisons'])}
                    result['seeded_comparison'] = seeded
        result['qualification_mode'] = 'candidate_same_invocation'
        result['selected_profile'] = wait_profile or 'legacy_zero_delay'
        result['selected_gate'] = ('T07' if wait_profile in ('fixed1', 'fixed2', 'fixed5')
                                   else 'T08' if wait_profile else receipt.get('gate'))
        result['capture'] = {'argv': argv, 'returncode': capture.returncode,
                             'stdout_sha256': _sha(capture.stdout.encode()),
                             'stderr_sha256': _sha(capture.stderr.encode()),
                             'receipt_pinning': 'generated_in_this_invocation'}
        if capture.returncode != 0 and result['status_level'] == 'directed':
            if (name in ('I-sb-00', 'I-lb-00') and capture.returncode == 1 and
                    receipt.get('status') == 'captured_nonpass'):
                result['capture']['legacy_comparator_nonpass'] = True
            else:
                result['status_level'] = 'failed'
                result['reason'] = 'capture command exited nonzero'
                result['first_failure'] = {'path': 'capture.returncode',
                                           'reason': str(capture.returncode)}
        return result
    except (OSError, ValueError, KeyError, IndexError, TypeError, RuntimeError,
            subprocess.TimeoutExpired) as error:
        return _outcome(name, 'failed',
                        f'candidate capture or evidence unavailable: {type(error).__name__}: {error}')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', required=True)
    parser.add_argument('--receipt', type=Path, required=True)
    parser.add_argument('--tests-root', type=Path, default=DEFAULT_TESTS_ROOT)
    parser.add_argument('--output', type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--live', action='store_true', help='historical one-profile live I-sw command')
    mode.add_argument('--candidate', action='store_true', help='capture and qualify one selected new ACT job')
    parser.add_argument('--wait-profile', choices=WAIT_PROFILES)
    parser.add_argument('--bench-root', type=Path, default=DEFAULT_BENCH_ROOT)
    args = parser.parse_args()
    if args.live and args.case != 'I-sw-00':
        parser.error('live qualification currently selects only I-sw-00')
    if args.wait_profile and not args.candidate:
        parser.error('--wait-profile requires --candidate')
    result = (run_candidate(args.case, args.receipt, bench_root=args.bench_root,
                            tests_root=args.tests_root, wait_profile=args.wait_profile)
              if args.candidate else
              run_live_isw(args.receipt, bench_root=args.bench_root,
                          tests_root=args.tests_root) if args.live else
              qualify(args.case, args.receipt, args.tests_root, bench_root=args.bench_root))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x') as output:
        output.write(json.dumps(result, sort_keys=True, indent=2) + '\n')
    return 0 if result['status_level'] == 'directed' else 2 if result['status_level'] == 'unsupported' else 1


if __name__ == '__main__':
    raise SystemExit(main())

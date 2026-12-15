"""Pure source-bounded Sail/RVFI control-flow and result comparison for T06."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
from pathlib import Path

from cv32e40s_act_breadth import (compare_reference_image,
                                       compare_retired_control_flow,
                                       compare_retired_writes)
from scripts.qualification.support.act_memory_map import RAM_BYTES, replay_data_writes


CASES = ('I-beq-00', 'I-jal-00', 'I-jalr-00')


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def failed(path: str, reason: str) -> dict:
    return {'schema': 'p1c-t06-sail-body-result/v1', 'status': 'failed',
            'first_mismatch': {'path': path, 'reason': reason},
            'legacy_signature_status': 'smoke_only'}


def image_from_package(package: dict) -> bytes:
    if (package.get('schema_version') != 1 or package.get('test_source') != 'ACT4'
            or package.get('isa') != 'rv32i' or package.get('entry') != 0):
        raise ValueError('ACT package identity changed')
    memory = bytearray(RAM_BYTES)
    occupied = bytearray(RAM_BYTES)
    for segment in package['segments']:
        base, size, file_size = (segment[k] for k in ('address', 'memory_size', 'file_size'))
        data = bytes.fromhex(segment['hex'])
        if (any(type(v) is not int for v in (base, size, file_size)) or base < 0
                or file_size < 0 or size < file_size or len(data) != file_size
                or base + size > RAM_BYTES or any(occupied[base:base + size])):
            raise ValueError('ACT LOAD segment invalid or overlapping')
        memory[base:base + file_size] = data
        occupied[base:base + size] = b'\x01' * size
    return ''.join(f'{int.from_bytes(memory[i:i + 4], "little"):08x}\n'
                   for i in range(0, RAM_BYTES, 4)).encode()


def _symbol_bounds(objdump: str, name: str) -> tuple[int, int]:
    kind = name.split('-')[1]
    labels = re.findall(r'^([0-9a-f]{8}) <(I_' + kind + r'_cg_[^>]+)>:',
                        objdump, re.MULTILINE)
    end = re.findall(r'^([0-9a-f]{8}) g\s+\.text.rvtest\s+[0-9a-f]{8} rvtest_code_end$',
                     objdump, re.MULTILINE)
    if not labels or len(end) != 1:
        raise ValueError('missing source test-body symbols')
    return int(labels[0][0], 16), int(end[0], 16)


def _instruction(words: list[int], pc: int) -> int:
    address = pc & ~3
    low = words[address // 4]
    if pc & 2:
        half = (low >> 16) & 0xffff
        if half & 3 == 3:
            high = words[address // 4 + 1] & 0xffff
            return half | high << 16
        return half
    half = low & 0xffff
    return low if half & 3 == 3 else half


def _assess(name: str, fixture: dict, manifest: dict, package_bytes: bytes,
            assembly_bytes: bytes, objdump_bytes: bytes, elf_bytes: bytes,
            sail_bytes: bytes, receipt_bytes: bytes) -> dict:
    if name not in CASES or fixture.get('schema') != 'p1c-t06-sail-body/v1':
        return failed('fixture.schema', 'unsupported case or fixture')
    case = fixture['cases'][name]
    inputs = {'assembly': assembly_bytes, 'package': package_bytes,
              'objdump': objdump_bytes, 'elf': elf_bytes,
              'sail_signature': sail_bytes}
    for key, data in inputs.items():
        if sha(data) != case[f'{key}_sha256']:
            return failed(f'inputs.{key}', 'pinned source/reference bytes changed')
    if (manifest.get('schema') != 'p1c-cv32e40s-act-breadth/v1'
            or manifest['cases'][name]['gate'] != 'T06'
            or manifest['cases'][name]['package_sha256'] != sha(package_bytes)
            or manifest['cases'][name]['sail_signature_sha256'] != sha(sail_bytes)):
        return failed('manifest.case', 'ACT manifest differs')
    source = assembly_bytes.decode()
    objdump = objdump_bytes.decode()
    first, end = _symbol_bounds(objdump, name)
    kind = name.split('-')[1]
    if (f'I_{kind}_cg_' not in source or first != case['first_label_pc']
            or end != case['code_end_pc'] or end <= first
            or len(case['body_pcs']) < 2 or case['body_pcs'][0] != first
            or case['body_pcs'][-1] != end):
        return failed('source.test_body', 'source-bounded body differs')
    package = json.loads(package_bytes)
    if package.get('test_id') != name:
        return failed('package.test_id', 'ACT case differs')
    image = image_from_package(package)
    words = [int(row, 16) for row in image.splitlines()]
    metadata = manifest['cases'][name]
    if sha(image) != metadata['image_sha256']:
        return failed('package.image', 'ACT generated image differs')
    receipt = json.loads(gzip.decompress(receipt_bytes))
    if (receipt.get('schema') != 'p1c-cv32e40s-act-breadth-run/v1'
            or receipt.get('case') != name or receipt.get('gate') != 'T06'
            or receipt.get('package_sha256') != sha(package_bytes)
            or receipt.get('image_sha256') != sha(image)
            or receipt.get('status') != 'captured_completion'
            or receipt.get('validator_status') != 'pass'
            or len(receipt.get('commands', [])) != 2
            or any(item.get('returncode') != 0 for item in receipt['commands'])):
        return failed('receipt.identity', 'saved execution identity differs')
    if (receipt.get('source_pins', {}).get('reference_wrapper_sha256') !=
            manifest['wrapper_sha256'] or
            receipt['source_pins'].get('core_revision') != manifest['core_revision']):
        return failed('receipt.source_pins', 'selected RTL differs')
    retired = receipt['retired']
    starts = [i for i, row in enumerate(retired)
              if int(row['pc'], 16) == first and not row['trap']]
    if len(starts) != 1:
        return failed('receipt.retired.first_label', 'test body entry missing or repeated')
    start = starts[0]
    stops = [i for i in range(start, len(retired))
             if int(retired[i]['pc'], 16) == end and not retired[i]['trap']]
    if len(stops) != 1:
        return failed('receipt.retired.code_end', 'test body exit missing or repeated')
    body = retired[start:stops[0] + 1]
    if len(body) != len(case['body_pcs']):
        return failed('receipt.retired.body_count',
                      f'observed {len(body)} source-bounded retirements; Sail {len(case["body_pcs"])}')
    for index, (row, pc) in enumerate(zip(body, case['body_pcs'])):
        path = f'receipt.retired.body[{index}]'
        if row['trap'] or int(row['pc'], 16) != pc:
            return failed(path, f'body trap or PC differs from Sail at {index}')
        if int(row['insn'], 16) != _instruction(words, pc):
            return failed(path + '.insn', 'retired instruction differs from ACT package')
    control = compare_retired_control_flow(body)
    if control['first_mismatch'] is not None:
        return failed('receipt.retired.control_flow', str(control['first_mismatch']))
    reference = [int(raw, 16) for raw in sail_bytes.decode().splitlines()]
    if len(reference) != (metadata['signature_end'] - metadata['signature_start']) // 4:
        return failed('inputs.sail_signature', 'signature range differs')
    edges = receipt['response_edges']
    comparison = compare_reference_image(image, edges, metadata['signature_start'], reference)
    for key in ('first_invalid', 'first_response_mismatch', 'first_signature_mismatch'):
        if comparison[key] is not None:
            return failed(f'receipt.{key}', str(comparison[key]))
    replay = replay_data_writes(image, edges['data'], receipt['final_written_words'])
    if replay['first_invalid'] is not None or replay['first_final_mismatch'] is not None:
        return failed('receipt.final_written_words', str(replay['first_invalid'] or replay['first_final_mismatch']))
    writes = compare_retired_writes(edges['data'], receipt['retired_mem_writes'])
    if writes['first_mismatch'] is not None:
        return failed('receipt.retired_mem_writes', str(writes['first_mismatch']))
    if receipt['terminal_bound_snapshot']['tohost_word'] != '00000001':
        return failed('receipt.terminal_bound_snapshot', 'terminal tohost is not one')
    if sha(receipt_bytes) != case['receipt_sha256']:
        return failed('receipt.sha256', 'saved receipt bytes changed')
    return {'schema': 'p1c-t06-sail-body-result/v1', 'status': 'directed_saved',
            'legacy_signature_status': 'smoke_only', 'first_mismatch': None,
            'case': name, 'body_retirements': len(body), 'signature_words': len(reference),
            'excluded_prefix_retirements': start,
            'excluded_tail_retirements': len(retired) - stops[0] - 1}


def assess(name: str, fixture: dict, manifest: dict, package_bytes: bytes,
           assembly_bytes: bytes, objdump_bytes: bytes, elf_bytes: bytes,
           sail_bytes: bytes, receipt_bytes: bytes) -> dict:
    try:
        return _assess(name, fixture, manifest, package_bytes, assembly_bytes,
                       objdump_bytes, elf_bytes, sail_bytes, receipt_bytes)
    except (KeyError, IndexError, TypeError, ValueError, UnicodeError, OSError) as error:
        return failed('inputs_or_receipt', f'malformed evidence: {type(error).__name__}: {error}')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', choices=CASES, required=True)
    for key in ('fixture', 'manifest', 'package', 'assembly', 'objdump',
                'elf', 'sail', 'receipt', 'output'):
        parser.add_argument(f'--{key}', type=Path, required=True)
    args = parser.parse_args()
    fixture = json.loads(gzip.decompress(args.fixture.read_bytes()))
    result = assess(args.case, fixture, json.loads(args.manifest.read_bytes()),
                    args.package.read_bytes(), args.assembly.read_bytes(),
                    args.objdump.read_bytes(), args.elf.read_bytes(),
                    args.sail.read_bytes(), args.receipt.read_bytes())
    args.output.write_text(json.dumps(result, sort_keys=True, indent=2) + '\n')
    return 0 if result['status'] == 'directed_saved' else 1


if __name__ == '__main__':
    raise SystemExit(main())

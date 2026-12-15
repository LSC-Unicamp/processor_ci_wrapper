"""Pure, pinned I-sw ACT receipt oracle; never promotes signature smoke."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
from pathlib import Path

from scripts.qualification.support.act_memory_map import RAM_BYTES, PRINTER_ADDRESS, replay_data_writes
from cv32e40s_act_breadth import compare_reference_image, compare_retired_writes


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _fail(path: str, reason: str) -> dict:
    return {'schema': 'p1c-act-per-case-result/v1', 'status': 'failed',
            'first_mismatch': {'path': path, 'reason': reason},
            'legacy_signature_status': 'smoke_only'}


def _image(package: dict) -> bytes:
    if (package.get('schema_version') != 1 or package.get('test_source') != 'ACT4'
            or package.get('test_id') != 'I-sw-00' or package.get('isa') != 'rv32i'
            or package.get('entry') != 0):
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


def _assess(expectation: dict, package_bytes: bytes, sail_bytes: bytes,
            assembly_bytes: bytes, manifest_bytes: bytes, receipt_bytes: bytes,
            source_root: Path) -> dict:
    if expectation.get('schema') != 'p1c-act-isw-expectation/v1':
        return _fail('expectation.schema', 'unsupported expectation')
    if expectation.get('case') != 'I-sw-00' or expectation.get('gate') != 'T03':
        return _fail('expectation.case', 'unsupported case identity')
    inputs = {'package': package_bytes, 'sail': sail_bytes, 'assembly': assembly_bytes,
              'manifest': manifest_bytes}
    for name, data in inputs.items():
        if _sha(data) != expectation['sha256'][name]:
            return _fail(f'inputs.{name}', 'pinned input bytes changed')
    # The saved expectation identifies historical source bytes. The current
    # breadth runner differs only in import paths after the command rename;
    # pin both identities rather than rewriting the immutable expectation.
    source_paths = {
        'p1c_cv32e40s_act_breadth.py': (
            source_root / 'scripts/cv32e40s_act_breadth.py',
            '2a87771438f0373d120da50fc11fa8aba4e80408c8a9343d2b171fc8c5efce8a',
            '070e5be02da2c195806fa150348d1518aa0c1a90a492536874a108acd495972f'),
        'p1c_act_memory_map.py': (
            source_root / 'scripts/qualification/support/act_memory_map.py',
            '86a2b6105363352b4c7831dbe0af5a7a08c008f4845d8f0b3717f77faa318806',
            '86a2b6105363352b4c7831dbe0af5a7a08c008f4845d8f0b3717f77faa318806'),
    }
    for name, (path, historical, current) in source_paths.items():
        if (not path.is_file() or expectation['sha256'].get(name) != historical
                or _sha(path.read_bytes()) != current):
            return _fail(f'source.{name}', 'oracle helper source changed')
    package = json.loads(package_bytes)
    manifest = json.loads(manifest_bytes)
    receipt = json.loads(gzip.decompress(receipt_bytes))
    case = manifest.get('cases', {}).get('I-sw-00')
    if (manifest.get('schema') != 'p1c-cv32e40s-act-breadth/v1' or not case
            or case.get('gate') != 'T03' or case.get('package_sha256') != _sha(package_bytes)
            or case.get('sail_signature_sha256') != _sha(sail_bytes)
            or package.get('oracle') != {'type': 'act4_tohost', 'address': case['tohost'],
                                         'pass_value': 1,
                                         'failure_rule': 'odd value greater than 1'}):
        return _fail('manifest.case', 'ACT reference identity changed')
    image = _image(package)
    if _sha(image) != case['image_sha256'] or receipt.get('image_sha256') != _sha(image):
        return _fail('receipt.image_sha256', 'selected ACT image differs')
    if (receipt.get('schema') != 'p1c-cv32e40s-act-breadth-run/v1'
            or receipt.get('case') != 'I-sw-00' or receipt.get('gate') != 'T03'
            or receipt.get('package_sha256') != _sha(package_bytes)
            or receipt.get('manifest_sha256') != _sha(manifest_bytes)):
        return _fail('receipt.identity', 'saved case identity changed')
    if (receipt.get('status') != 'captured_completion'
            or receipt.get('validator_status') != 'pass'
            or len(receipt.get('commands', [])) != 2
            or any(command.get('returncode') != 0 for command in receipt['commands'])):
        return _fail('receipt.execution', 'capture did not complete')
    if (receipt.get('source_pins', {}).get('reference_wrapper_sha256') !=
            manifest.get('wrapper_sha256') or
            receipt['source_pins'].get('core_revision') != manifest.get('core_revision')):
        return _fail('receipt.source_pins', 'selected RTL source differs')
    try:
        sail = [int(line, 16) for line in sail_bytes.decode().splitlines()]
    except ValueError:
        return _fail('inputs.sail', 'invalid Sail word')
    if len(sail) != (case['signature_end'] - case['signature_start']) // 4:
        return _fail('inputs.sail', 'Sail signature length differs')
    # The first three explicit SW source values are independently present in
    # assembly comments and at Sail signature word positions 1, 3, 5.
    assembly = assembly_bytes.decode()
    source_values = [int(raw, 16) for raw in re.findall(
        r'RVTEST_TESTDATA_LOAD_INT\([^\n]*?# load rs2: x\d+ = 0x([0-9a-fA-F]+)', assembly)[:3]]
    if (len(source_values) != 3 or source_values != [sail[i] for i in (1, 3, 5)]
            or len(re.findall(r'^\s+sw x\d+, [+-]?\d+\(x\d+\) # perform store$',
                              assembly, re.MULTILINE)) < 3):
        return _fail('inputs.assembly', 'independent first-three SW anchors changed')
    anchors = [(case['signature_start'] + 4 * i, value)
               for i, value in zip((1, 3, 5), source_values)]
    edges = receipt.get('response_edges')
    if not isinstance(edges, dict) or set(edges) != {'core', 'data'}:
        return _fail('receipt.response_edges', 'missing response port')
    for port in ('core', 'data'):
        prior = -1
        for index, edge in enumerate(edges[port]):
            path = f'receipt.response_edges.{port}[{index}]'
            if (not isinstance(edge, dict) or set(edge) !=
                    {'tick', 'write', 'address', 'mask', 'wdata', 'rdata'}
                    or any(type(edge[k]) is not int for k in edge)
                    or edge['tick'] <= prior or edge['write'] not in (0, 1)
                    or edge['address'] < 0 or edge['address'] > 0xffffffff
                    or edge['mask'] < 0 or edge['mask'] > 15
                    or any(not 0 <= edge[k] <= 0xffffffff for k in ('wdata', 'rdata'))):
                return _fail(path, 'malformed or unordered accepted response')
            prior = edge['tick']
            if (port == 'core' and (edge['write'] or edge['address'] >= RAM_BYTES)
                    or port == 'data' and edge['address'] >= RAM_BYTES and
                    not (edge['write'] and edge['address'] == PRINTER_ADDRESS)):
                return _fail(path, 'response outside selected bus map')
    data_writes = [e for e in edges['data'] if e['write']]
    anchored = [e for e in data_writes if e['address'] in {a for a, _ in anchors}]
    if (len(anchored) != 3 or
            [(e['address'], e['mask'], e['wdata']) for e in anchored] !=
            [(address, 15, value) for address, value in anchors]):
        return _fail('receipt.response_edges.data.anchors', 'assembly/Sail SW plan differs')
    tohost = [e for e in data_writes if e['address'] == case['tohost']]
    if len(tohost) != 1 or tohost[0]['mask'] != 15 or tohost[0]['wdata'] != 1:
        return _fail('receipt.response_edges.data.tohost', 'expected one terminal SW of one')
    final = receipt.get('final_written_words')
    touched = {e['address'] & ~3 for e in data_writes if e['address'] < RAM_BYTES}
    if (not isinstance(final, list) or len(final) != len(touched)
            or {e.get('address') for e in final if isinstance(e, dict)} != touched):
        return _fail('receipt.final_written_words', 'touched RAM word set differs')
    replay = replay_data_writes(image, edges['data'], final)
    if replay['first_invalid'] is not None or replay['first_final_mismatch'] is not None:
        return _fail('receipt.final_written_words', str(replay['first_invalid'] or replay['first_final_mismatch']))
    reference = compare_reference_image(image, edges, case['signature_start'], sail)
    for key in ('first_invalid', 'first_response_mismatch', 'first_signature_mismatch'):
        if reference[key] is not None:
            return _fail(f'receipt.{key}', str(reference[key]))
    retired = compare_retired_writes(edges['data'], receipt.get('retired_mem_writes', []))
    if retired['first_mismatch'] is not None:
        return _fail('receipt.retired_mem_writes', str(retired['first_mismatch']))
    if (receipt.get('terminal_bound_snapshot', {}).get('tohost_word') != '00000001'
            or next((row['value'] for row in final if row['address'] == case['tohost']), None) != 1):
        return _fail('receipt.terminal_bound_snapshot', 'final tohost state differs')
    if _sha(receipt_bytes) != expectation['sha256']['receipt']:
        return _fail('receipt.sha256', 'saved receipt bytes changed')
    return {'schema': 'p1c-act-per-case-result/v1', 'status': 'directed_saved',
            'first_mismatch': None, 'legacy_signature_status': 'smoke_only',
            'case': 'I-sw-00', 'gate': 'T03', 'core_responses': len(edges['core']),
            'data_responses': len(edges['data']), 'anchored_stores': len(anchors),
            'sail_signature_words': len(sail), 'final_ram_words': len(final)}


def assess(expectation: dict, package_bytes: bytes, sail_bytes: bytes,
           assembly_bytes: bytes, manifest_bytes: bytes, receipt_bytes: bytes,
           source_root: Path) -> dict:
    """Check one saved real-core result, preserving malformed input as failure."""
    try:
        return _assess(expectation, package_bytes, sail_bytes, assembly_bytes,
                       manifest_bytes, receipt_bytes, source_root)
    except (KeyError, IndexError, TypeError, ValueError, UnicodeError, OSError) as exc:
        return _fail('inputs_or_receipt', f'malformed pinned evidence: {type(exc).__name__}: {exc}')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('expectation', 'package', 'sail', 'assembly', 'manifest', 'receipt', 'output'):
        parser.add_argument(f'--{name}', type=Path, required=True)
    args = parser.parse_args()
    result = assess(json.loads(args.expectation.read_bytes()), args.package.read_bytes(),
                    args.sail.read_bytes(), args.assembly.read_bytes(),
                    args.manifest.read_bytes(), args.receipt.read_bytes(),
                    Path(__file__).resolve().parents[1])
    args.output.write_text(json.dumps(result, sort_keys=True, indent=2) + '\n')
    return 0 if result['status'] == 'directed_saved' else 1


if __name__ == '__main__':
    raise SystemExit(main())

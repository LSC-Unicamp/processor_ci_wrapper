"""Pure independent Sail signature and response replay for the pinned I-sw run."""

import copy
import gzip
import hashlib
import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import p1c_cv32e40s_act_breadth as breadth


def test_i_sw_saved_response_and_full_sail_signature_with_mutants():
    package_path = breadth.PACKAGE_ROOT / 'I-sw-00.json'
    reference_path = breadth.REFERENCE_DIR / 'I-sw-00.sig'
    if not package_path.is_file() or not reference_path.is_file():
        pytest.skip('pinned external ACT package/reference is unavailable')
    path = ROOT / 'docs/p1c-act-I-sw-00-corrected-map-2026-12-13.json.gz'
    assert hashlib.sha256(path.read_bytes()).hexdigest() == (
        '9bb440c9eabddebbb44e0deac097a750d62ef05ba75b8a1865ac6e8957014324')
    saved = json.loads(gzip.decompress(path.read_bytes()))
    manifest = json.loads(breadth.MANIFEST.read_text())
    item = manifest['cases']['I-sw-00']
    assert hashlib.sha256(package_path.read_bytes()).hexdigest() == item['package_sha256']
    assert hashlib.sha256(reference_path.read_bytes()).hexdigest() == item['sail_signature_sha256']
    sys.path.insert(0, str(breadth.TESTS))
    from riscv_test_runner.core.package import initial_memory
    memory = initial_memory(json.loads(package_path.read_text()), supported_isa={'rv32i', 'rv32im'})
    image = ''.join(
        f"{int.from_bytes(bytes(memory.get(address + lane, 0) for lane in range(4)), 'little'):08x}\n"
        for address in range(0, 524288, 4)).encode()
    assert hashlib.sha256(image).hexdigest() == item['image_sha256']
    expected = [int(line, 16) for line in reference_path.read_text().splitlines()]
    comparison = breadth.compare_reference_image(
        image, saved['response_edges'], item['signature_start'], expected)
    assert comparison['signature_words'] == 15220
    assert comparison['observed_signature_sha256'] == item['sail_signature_sha256']
    assert all(comparison[key] is None for key in
               ('first_signature_mismatch', 'first_response_mismatch', 'first_invalid'))
    assert breadth.compare_retired_writes(
        saved['response_edges']['data'], saved['retired_mem_writes'])['first_mismatch'] is None

    changed = copy.deepcopy(saved['response_edges'])
    write = next(edge for edge in reversed(changed['data'])
                 if edge['write'] and item['signature_start'] <= edge['address'] < item['signature_end'])
    write['wdata'] ^= 1
    assert breadth.compare_reference_image(
        image, changed, item['signature_start'], expected)['first_signature_mismatch'] is not None
    changed = copy.deepcopy(saved['response_edges'])
    next(edge for edge in changed['data'] if not edge['write'])['rdata'] ^= 1
    assert breadth.compare_reference_image(
        image, changed, item['signature_start'], expected)['first_response_mismatch'] is not None

"""Pure replay of the one pinned selected-instance GHDL value observation."""

import difflib
import hashlib
import json
from pathlib import Path

import pytest

from core.neorv32_record_binding import SOURCES
from scripts.p2a_neorv32_selected_generic_probe import (
    ANCHOR, INSTANCE_PATH, SOURCE_ROOT, observer_process, parse_reports,
    selected_types, sha,
)


FIXTURES = Path(__file__).resolve().parent / 'fixtures'
RECEIPT = FIXTURES / 'p2a_neorv32_selected_generic_receipt.json'
DIFF = FIXTURES / 'p2a_neorv32_selected_generic_observer.diff'
RAW = FIXTURES / 'p2a_neorv32_selected_generic_run.stdout'


def test_pinned_selected_instance_values_and_disposable_diff_replay():
    assert sha(RECEIPT) == '8916f38b47f47b85c8628976724a5d3a231b640f79986268023ab0b1803c852b'
    assert sha(DIFF) == 'e1a944550ac384f0d117daa44946e377ce7212ec239e16725890d51202858909'
    assert sha(RAW) == '43729be758d00f9e938cb33d5e4e814f81b37c6ddedcac861ad609d1390947d6'
    receipt = json.loads(RECEIPT.read_text())
    assert receipt['status'] == 'observed'
    assert receipt['original_cpu_sha256'] == SOURCES[-1][1]
    assert len(receipt['commands']) == 4
    assert all(command['returncode'] == 0 for command in receipt['commands'])
    assert receipt['commands'][-1]['stdout_sha256'] == sha(RAW)
    assert receipt['observer_diff_sha256'] == sha(DIFF)

    original_path = SOURCE_ROOT / SOURCES[-1][0]
    assert sha(original_path) == SOURCES[-1][1]
    original = original_path.read_text()
    kinds = selected_types(original)
    assert original.count(ANCHOR) == 1
    instrumented = original.replace(ANCHOR, '\n' + observer_process(kinds) + ANCHOR)
    expected_diff = ''.join(difflib.unified_diff(
        original.splitlines(keepends=True), instrumented.splitlines(keepends=True),
        fromfile='original/neorv32_cpu.vhd', tofile='disposable/neorv32_cpu.vhd',
    ))
    assert DIFF.read_text() == expected_diff
    assert receipt['instrumented_cpu_sha256'] == hashlib.sha256(
        instrumented.encode()).hexdigest()
    observed = parse_reports(RAW.read_bytes(), kinds)
    assert observed == receipt['observation']
    assert observed['instance_path'] == INSTANCE_PATH
    assert len(observed['generics']) == 47

    with pytest.raises(ValueError, match='instance path differs'):
        parse_reports(RAW.read_bytes().replace(INSTANCE_PATH.encode(), b':wrong_instance:'), kinds)
    with pytest.raises(ValueError, match='Expected 47 ordered'):
        parse_reports(b''.join(line for line in RAW.read_bytes().splitlines(keepends=True)
                               if b'|NUM_HW_TRIGGERS|' not in line), kinds)

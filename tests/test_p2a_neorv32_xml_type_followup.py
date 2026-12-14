"""Preflight must fail closed before the bounded tool invocation."""

import copy
import json
from pathlib import Path
import sys
from unittest import mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import p2a_neorv32_xml_type_followup as followup


def fixtures():
    saved = json.loads(followup.ORIGINAL.read_text())
    baseline = json.loads(followup.BASELINE.read_text())
    drift = json.loads(followup.DRIFT.read_text())
    case = baseline['configs']['neorv32']
    source_root = Path(case['source_root'])
    source_bytes = [(source_root / rel).read_bytes() for rel in case['wrapper_selected_rtl']]
    # The comparator exercises the saved receipt against its original config.
    # The current config is independently tested by current-route checks.
    config_bytes = followup.git(
        source_root.parents[1], 'show',
        f'{followup.PREPARED_REV}:config/cores/neorv32.json',
    )
    return saved, baseline, drift, source_bytes, config_bytes


def test_pure_comparator_rejects_changed_observations_and_missing_pins_before_tool():
    saved, baseline, drift, source_bytes, config_bytes = fixtures()
    with mock.patch.object(followup.subprocess, 'run', side_effect=AssertionError('tool called')) as spy:
        assert followup.compare_pins(saved, baseline, drift, source_bytes, config_bytes)
        for change in ('subtype', 'trace', 'missing_pin'):
            altered = copy.deepcopy(saved)
            if change == 'subtype':
                altered['generics']['declarations'][0]['type'] = 'boolean'
                altered['generics']['declarations'][0]['type_status'] = 'observed'
            elif change == 'trace':
                next(p for p in altered['ports'] if p['name'] == 'trace_o')['type'] = 'other_t'
            else:
                altered['source_order_and_hashes'].pop()
            with pytest.raises(ValueError):
                followup.compare_pins(altered, baseline, drift, source_bytes, config_bytes)
        spy.assert_not_called()


def test_cli_existing_report_preserves_bytes_before_pins_or_subprocess(tmp_path):
    report = tmp_path / 'accepted.json'
    original = b'{"accepted":true}\n'
    report.write_bytes(original)
    with (mock.patch.object(followup, 'OUTPUT', report),
          mock.patch.object(followup, 'ORIGINAL') as pins,
          mock.patch.object(followup, 'run_once') as runner,
          mock.patch.object(followup.subprocess, 'run') as subprocess_run):
        assert followup.main([]) != 0
        pins.read_text.assert_not_called()
        runner.assert_not_called()
        subprocess_run.assert_not_called()
    assert report.read_bytes() == original


def test_cli_unavailable_result_exits_nonzero(tmp_path):
    with (mock.patch.object(followup, 'OUTPUT', tmp_path / 'missing.json'),
          mock.patch.object(followup, 'run_once', return_value={'status': 'unavailable'})):
        assert followup.main([]) == 1

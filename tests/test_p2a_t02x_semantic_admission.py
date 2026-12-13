"""Pure selected T02x saved-observation admission controls."""

import hashlib
import json
from pathlib import Path
from unittest import mock

import pytest

import main
from core import t02x_semantic_admission as admission


ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path('/home/gabcro/Code/Processor_CI/RV-Bench/cores/T02x')
CONFIG = ROOT / 'tests/fixtures/t02x_original_known_bad.json'
KEY = 't02x_readonly_instruction_opt_in'


def _selected():
    config = json.loads(CONFIG.read_text())
    config['interface'][KEY] = True
    return config


def test_selected_cpu_semantics_are_admitted_without_affecting_false_route():
    selected = _selected()
    assert main._preflight_t02x_readonly_instruction_opt_in(
        selected, 'T02x', SOURCE, False, True)
    selected['interface'][KEY] = False
    with mock.patch.object(admission, 'admit_selected_t02x_semantics',
                           side_effect=AssertionError('false route replayed GHDL')):
        assert not main._preflight_t02x_readonly_instruction_opt_in(
            selected, 'T02x', SOURCE, False, True)


def test_saved_artifact_drift_and_swapped_roles_fail_before_render(tmp_path):
    selected = _selected()
    saved = json.loads(admission.ARTIFACT.read_text())
    saved['role_groups']['instruction'][0] = 'data_req_o'
    changed = tmp_path / 'ports.json'
    changed.write_text(json.dumps(saved))
    with mock.patch.object(admission, 'ARTIFACT', changed):
        with pytest.raises(ValueError, match='artifact SHA-256 drift'):
            main._preflight_t02x_readonly_instruction_opt_in(
                selected, 'T02x', SOURCE, False, True)
        with mock.patch.object(admission, 'ARTIFACT_SHA256',
                               hashlib.sha256(changed.read_bytes()).hexdigest()):
            with pytest.raises(ValueError, match='role evidence differs'):
                main._preflight_t02x_readonly_instruction_opt_in(
                    selected, 'T02x', SOURCE, False, True)
    selected['generic_map'] = {'N_HWLP': 2}
    with pytest.raises(ValueError, match='omitted original-top generics'):
        main._preflight_t02x_readonly_instruction_opt_in(
            selected, 'T02x', SOURCE, False, True)

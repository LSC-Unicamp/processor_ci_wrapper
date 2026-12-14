"""One fixed selected source per language, with two repeatable staged verdicts."""

from pathlib import Path

import pytest

from core.simple_axi4_single_staged_validation import validate_staged_simple_axi4_single
from test_p4a_simple_sv_public_accepted import render as render_sv
from test_p4a_simple_vhdl_public_accepted import _render as render_vhdl


@pytest.mark.parametrize('is_vhdl', [False, True])
def test_two_pinned_selected_runs_match(tmp_path: Path, is_vhdl: bool) -> None:
    results = []
    candidates = []
    for index in range(2):
        work = tmp_path / f'job_{index}'
        if is_vhdl:
            candidate, source = render_vhdl(work, True)
        else:
            source, candidate = render_sv(work, True)
        results.append(validate_staged_simple_axi4_single(
            candidate, work / 'validation', is_vhdl=is_vhdl,
            source_files=(source,)))
        candidates.append(candidate.read_bytes())
    assert candidates[0] == candidates[1]
    assert results[0]['status'] == results[1]['status'] == 'pass'
    assert results[0]['result'] == results[1]['result']


@pytest.mark.parametrize('is_vhdl', [False, True])
def test_changed_staged_candidate_rejects_before_build(tmp_path: Path, is_vhdl: bool) -> None:
    if is_vhdl:
        candidate, source = render_vhdl(tmp_path, True)
    else:
        source, candidate = render_sv(tmp_path, True)
    candidate.write_bytes(candidate.read_bytes() + b'\n')
    with pytest.raises(RuntimeError, match='input drift'):
        validate_staged_simple_axi4_single(
            candidate, tmp_path / 'validation', is_vhdl=is_vhdl,
            source_files=(source,))
    assert not (tmp_path / 'validation').exists()

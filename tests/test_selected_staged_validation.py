"""Selected AHB and simple AXI4 staged validation."""

from __future__ import annotations

# test_p2c_ahb_single_validated.py

from pathlib import Path

from unittest import mock

import pytest

from core.ahb_single_staged_validation import validate_staged_ahb_single

from test_p1a_ahb_public_profile import render

ROOT = Path(__file__).resolve().parents[1]

@pytest.mark.parametrize('is_vhdl', [False, True])
def test_staged_selected_ahb_store_readback(tmp_path: Path, is_vhdl: bool):
    suffix = 'vhd' if is_vhdl else 'sv'
    fixture = ROOT / f'core/fixtures/ahb_single_staged_core.{suffix}'
    source, _, candidate = render(
        tmp_path / 'selected', vhdl=is_vhdl, core_text=fixture.read_text())
    result = validate_staged_ahb_single(
        candidate, tmp_path / 'validation', is_vhdl=is_vhdl,
        source_files=(source,))
    assert result['status'] == 'pass'
    assert result['result'].startswith('AHB_PUBLIC_')
    assert all(call['returncode'] == 0 for call in result['calls'])

def test_staged_ahb_rejects_wrong_selected_source_without_launch(tmp_path: Path):
    source = tmp_path / 'wrong.sv'
    source.write_text('module fixture_core; endmodule\n')
    candidate = tmp_path / 'candidate.sv'
    candidate.write_text('module processorci_top; endmodule\n')
    with pytest.raises(RuntimeError, match='input drift'):
        validate_staged_ahb_single(candidate, tmp_path / 'validation',
                                   is_vhdl=False, source_files=(source,))
    assert not (tmp_path / 'validation').exists()

def test_staged_ahb_rejects_replaced_memory_sink_before_launch(tmp_path: Path):
    fixtures = tmp_path / 'fixtures'
    fixtures.mkdir()
    source = fixtures / 'ahb_single_staged_core.sv'
    bench = fixtures / 'ahb_single_staged_tb.sv'
    source.write_bytes((ROOT / 'core/fixtures/ahb_single_staged_core.sv').read_bytes())
    original = (ROOT / 'core/fixtures/ahb_single_staged_tb.sv').read_text()
    assert 'stored_word[15:8] <= core_data_out[15:8]' in original
    bench.write_text(original.replace('stored_word[15:8] <= core_data_out[15:8]',
                                      'stored_word[15:8] <= 8\'h33'))
    candidate = tmp_path / 'candidate.sv'
    candidate.write_text('module processorci_top; endmodule\n')
    with mock.patch('core.ahb_single_staged_validation._FIXTURES', fixtures), \
            pytest.raises(RuntimeError, match='input drift: .*ahb_single_staged_tb.sv'):
        validate_staged_ahb_single(candidate, tmp_path / 'validation',
                                   is_vhdl=False, source_files=(source,))
    assert not (tmp_path / 'validation').exists()

# test_p2c_simple_axi4_single_validated.py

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

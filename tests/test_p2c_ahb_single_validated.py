"""Selected generated AHB candidate executes against an independent delayed sink."""

from pathlib import Path

import pytest

from core.ahb_single_staged_validation import validate_staged_ahb_single
from test_p1a_ahb_public_profile import render


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize('is_vhdl', [False, True])
def test_staged_selected_ahb_read_result(tmp_path: Path, is_vhdl: bool):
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

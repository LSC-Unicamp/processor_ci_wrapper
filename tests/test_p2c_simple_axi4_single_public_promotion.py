"""Real public selected simple AXI4 Single staged promotion, SV and VHDL."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

import main
from test_p4a_simple_sv_public_accepted import CHANNELS, source_core
from test_p4a_simple_vhdl_public_accepted import _core as vhdl_core


EXPECTED = {
    False: '8637de6afdf17bbfc21f9e138caba6a4fa1a7ae52e5a578ad7312aff81fe2dcf',
    True: '880cf38d090df06417b33be357a219e21dbac589a96ae2b8dd98afc054c2eb60',
}


def _inputs(root: Path, is_vhdl: bool) -> tuple[Path, Path, Path]:
    source, config, output = (root / name for name in ('source', 'config', 'output'))
    source.mkdir(parents=True)
    config.mkdir()
    selected = source / ('fixture_core.vhd' if is_vhdl else 'core.sv')
    selected.write_text(vhdl_core() if is_vhdl else source_core())
    (config / 'fixture.json').write_text(json.dumps({
        'files': [selected.name], 'top_module': 'fixture_core',
        'interface': {
            'bus_type': 'AXI', 'memory_interface': 'Single',
            'accepted_handshake_opt_in': True,
            'axi4_capability_profile': 'simple32-id4-onebeat-okay-v1',
        },
        'connections': {f'AXI_{name}': f'AXI_{name}' for name in CHANNELS},
    }))
    return source, config, output


def _build(source: Path, config: Path, output: Path) -> None:
    main.build_wrapper(
        str(config), 'fixture', 10, 'unused', str(source), str(output),
        False, False, require_selected_p2b_binding=True,
        selected_adapter_validate=True,
    )


@pytest.mark.parametrize('is_vhdl', [False, True])
def test_two_public_promotions_and_source_drift_preserve_known_good(
    tmp_path: Path, is_vhdl: bool,
) -> None:
    extension = 'vhd' if is_vhdl else 'sv'
    outputs = []
    for index in range(2):
        root = tmp_path / f'job_{index}'
        source, config, output = _inputs(root, is_vhdl)
        _build(source, config, output)
        candidate = output / f'fixture.{extension}'
        assert candidate.is_file()
        assert hashlib.sha256(candidate.read_bytes()).hexdigest() == EXPECTED[is_vhdl]
        assert not list(root.glob('.wrapper-candidate-*'))
        outputs.append(candidate.read_bytes())
    assert outputs[0] == outputs[1]

    # A same-address read is part of this exact selected program. A changed
    # read address must not replace a wrapper that passed the stateful oracle.
    first = tmp_path / 'job_0'
    selected = first / 'source' / ('fixture_core.vhd' if is_vhdl else 'core.sv')
    before = selected.read_text()
    old, new = (('AXI_ARADDR <= x"00001040"', 'AXI_ARADDR <= x"00001044"') if is_vhdl
                else ("assign AXI_ARADDR = 32'h00001040;", "assign AXI_ARADDR = 32'h00001044;"))
    assert before.count(old) == 1
    selected.write_text(before.replace(old, new, 1))
    with pytest.raises(RuntimeError, match='input drift'):
        _build(first / 'source', first / 'config', first / 'output')
    assert (first / 'output' / f'fixture.{extension}').read_bytes() == outputs[0]
    assert not list(first.glob('.wrapper-candidate-*'))

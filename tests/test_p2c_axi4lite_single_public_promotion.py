"""Two real staged public promotions and known-good preservation per language."""

import hashlib
import json
from pathlib import Path

import pytest

import main
from core.p4b_generation_profile import selected_single_profile_id
from test_p2c_axi4lite_single_validated import (
    CHANNELS, EXPECTED, SOURCE, VHDL_EXPECTED, VHDL_SOURCE,
)


@pytest.mark.parametrize('is_vhdl', [False, True])
def test_axi4lite_single_public_staged_repeat(tmp_path: Path, is_vhdl: bool):
    suffix = 'vhd' if is_vhdl else 'sv'
    source = tmp_path / 'source'
    config = tmp_path / 'config'
    source.mkdir()
    config.mkdir()
    selected = source / f'fixture_core.{suffix}'
    selected.write_bytes((VHDL_SOURCE if is_vhdl else SOURCE).read_bytes())
    (config / 'fixture.json').write_text(json.dumps({
        'files': [selected.name], 'top_module': 'fixture_core',
        'interface': {
            'bus_type': 'AXI-Lite', 'memory_interface': 'Single',
            'decoupled_write_opt_in': True,
            'axi4lite_capability_profile': 'lite32-serial-okay-cancel-v1',
        },
        'connections': {name: name for name in CHANNELS},
    }))
    expected = VHDL_EXPECTED if is_vhdl else EXPECTED

    def run(output: Path, *, machine_profile: bool = False):
        return main.build_wrapper(
            str(config), 'fixture', 10, 'unused', str(source),
            str(output), False, False,
            require_selected_p2b_binding=True,
            selected_adapter_validate=True,
            **({'p4b_profile': selected_single_profile_id('axi4lite_single', is_vhdl)}
               if machine_profile else {}),
        )

    promoted = []
    for index in range(2):
        output = tmp_path / f'output_{index}'
        profile = run(output, machine_profile=index == 1)
        candidate = output / f'fixture.{suffix}'
        assert hashlib.sha256(candidate.read_bytes()).hexdigest() == expected
        if index == 1:
            assert profile['candidate_sha256'] == expected
            assert profile['verified_harness_backing'] == 'single_shared'
            assert profile['cpu_physical_backing'] == 'unknown'
            assert profile['harness_address_base_bytes'] == 0x1000
            assert profile['harness_write_mask'] == 'byte_select'
        else:
            assert profile is None
        promoted.append(candidate.read_bytes())
    assert promoted[0] == promoted[1]

    # This source mutation leaves the declared ports intact, so it reaches
    # the staged validator's exact input pin and must preserve known-good.
    selected.write_bytes(selected.read_bytes() + b'\n')
    with pytest.raises(RuntimeError, match='input drift'):
        run(tmp_path / 'output_0', machine_profile=True)
    assert (tmp_path / 'output_0' / f'fixture.{suffix}').read_bytes() == promoted[0]
    assert not list(tmp_path.glob('.wrapper-candidate-*'))

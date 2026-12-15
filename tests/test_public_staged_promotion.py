"""Public staged promotion for the selected single bus profiles."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path

import pytest

import main
from core.ahb_rendered_binding import admit_rendered_ahb_single
from core.ahb_single_staged_validation import _PINS
from core.p4b_generation_profile import selected_single_profile_id
from test_p1a_ahb_public_profile import PORTS, PROFILE
from test_p2c_axi4lite_single_validated import (
    CHANNELS as LITE_CHANNELS, EXPECTED as LITE_EXPECTED,
    SOURCE, VHDL_EXPECTED as LITE_VHDL_EXPECTED, VHDL_SOURCE,
)
from test_p4a_simple_sv_public_accepted import CHANNELS as SIMPLE_CHANNELS, source_core
from test_p4a_simple_vhdl_public_accepted import _core as vhdl_core

ROOT = Path(__file__).resolve().parents[1]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.parametrize('is_vhdl', [False, True])
def test_two_public_ahb_promotions_and_source_drift(tmp_path: Path,
                                                    is_vhdl: bool):
    memory = re.search(r'^MemAvailable:\s+(\d+)',
                       Path('/proc/meminfo').read_text(), re.M)
    assert memory and int(memory.group(1)) >= 12 * 1024 * 1024
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    suffix = 'vhd' if is_vhdl else 'sv'
    source_dir = tmp_path / 'source'
    config_dir = tmp_path / 'config'
    source_dir.mkdir()
    config_dir.mkdir()
    selected = source_dir / f'core.{suffix}'
    selected.write_bytes((ROOT / f'core/fixtures/ahb_single_staged_core.{suffix}').read_bytes())
    config = config_dir / 'fixture.json'
    config.write_text(json.dumps({
        'files': [selected.name], 'top_module': 'fixture_core',
        'interface': {
            'bus_type': 'AHB', 'memory_interface': 'Single',
            'ahb_single_opt_in': True, 'ahb_capability_profile': PROFILE,
        },
        'connections': {name: name for name in PORTS},
    }))
    source_hash = _sha(selected)
    assert source_hash == _PINS[is_vhdl]['source']
    config_hash = _sha(config)
    generated_hashes = []
    for number in (1, 2):
        output = tmp_path / f'job{number}' / 'output'
        output.mkdir(parents=True)
        wrapper = output / f'fixture.{suffix}'
        wrapper.write_bytes(b'prior-known-good-wrapper\n')
        main.build_wrapper(str(config_dir), 'fixture', 10, 'unused',
                           str(source_dir), str(output), False, False,
                           selected_adapter_validate=True)
        generated_hashes.append(_sha(wrapper))
        binding = admit_rendered_ahb_single(wrapper, is_vhdl=is_vhdl)
        assert binding.wrapper_sha256 == generated_hashes[-1]
        assert ('HREADYOUT', 'HREADY') in binding.adapter_edges
        assert ('HRDATA', 'HRDATA') in binding.processor_edges
        assert tuple(path.name for path in output.iterdir()) == (wrapper.name,)
        assert not list(output.parent.glob('.wrapper-candidate-*'))
        assert _sha(selected) == source_hash and _sha(config) == config_hash
    assert generated_hashes == [_PINS[is_vhdl]['candidate']] * 2
    existing = tmp_path / 'job1' / 'output' / f'fixture.{suffix}'
    before = existing.read_bytes()
    selected.write_bytes(selected.read_bytes() + b'\n')
    with pytest.raises(RuntimeError, match='AHB staged validation input drift'):
        main.build_wrapper(str(config_dir), 'fixture', 10, 'unused',
                           str(source_dir), str(existing.parent), False, False,
                           selected_adapter_validate=True)
    assert existing.read_bytes() == before
    assert tuple(path.name for path in existing.parent.iterdir()) == (existing.name,)
    assert not list(existing.parent.parent.glob('.wrapper-candidate-*'))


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
        'connections': {name: name for name in LITE_CHANNELS},
    }))
    expected = LITE_VHDL_EXPECTED if is_vhdl else LITE_EXPECTED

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


SIMPLE_EXPECTED = {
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
        'connections': {f'AXI_{name}': f'AXI_{name}' for name in SIMPLE_CHANNELS},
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
        assert hashlib.sha256(candidate.read_bytes()).hexdigest() == SIMPLE_EXPECTED[is_vhdl]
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

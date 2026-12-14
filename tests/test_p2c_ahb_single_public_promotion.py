"""Real selected public AHB generation validates before promoting its candidate."""

import hashlib
import json
from pathlib import Path
import re
import shutil

import pytest

import main
from core.ahb_rendered_binding import admit_rendered_ahb_single
from core.ahb_single_staged_validation import _PINS
from test_p1a_ahb_public_profile import PORTS, PROFILE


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

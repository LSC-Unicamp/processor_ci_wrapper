"""Selected VHDL byte-mask route and one pinned generated-wrapper readback."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
from pathlib import Path
from unittest import mock

import main
from core.hdl_process import (
    _render_vhdl_verification_top,
    _require_vhdl_memory_byte_select_wrapper,
    validate_wrapper_simulation,
)
from core.neorv32_record_binding import SOURCES, preflight
from test_p4b_neorv32_selected_split_images import _active, _snapshots


ROOT = Path(__file__).resolve().parents[1]
BENCH = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
SOURCE = BENCH / 'cores/neorv32'
CONFIG = BENCH / 'config/cores/neorv32.json'
WRAPPER = ROOT / 'tests/fixtures/p4c_neorv32_selected_wrapper.vhd'
LEGACY = ROOT / 'tests/fixtures/vhdl_response_parity/processorci_top.vhd'
INSTRUCTIONS = (0x000000A3, 0x00002103, 0x02202E23, 0x0000006F)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_public_byte_select_selection_fails_closed(tmp_path, monkeypatch, capsys):
    _require_vhdl_memory_byte_select_wrapper(WRAPPER, True)
    for dual, expected in (
        (False, 'd5373e72c77b6fce8dc98dffeb626977b0ec5940db92bc333bd0fb7ee8ff5bb0'),
        (True, '29d80ca68f4ea24ee2e16a02c36cdb39cb0d57a2022f3ac8c933c3f6b0f2cafc'),
    ):
        assert hashlib.sha256(_render_vhdl_verification_top(dual).encode()).hexdigest() == expected
    assert _render_vhdl_verification_top(True, True).count('BYTE_MASK_OPT_IN => true') == 2

    for text, dual in (
        (LEGACY.read_text(), False),
        (WRAPPER.read_text().replace('core_sel       : out std_logic_vector(3 downto 0)',
                                     'core_sel       : out std_logic_vector(7 downto 0)'), True),
        (WRAPPER.read_text().replace('data_mem_sel       : out',
                                     'data_mem_sel       : in '), True),
    ):
        invalid = tmp_path / 'invalid.vhd'
        invalid.write_text(text)
        build = tmp_path / 'must_not_build'
        try:
            validate_wrapper_simulation('fixture', [], [], wrapper_path=invalid,
                                        build_dir=build, is_vhdl=True,
                                        second_memory=dual,
                                        vhdl_memory_byte_select=True)
        except ValueError as exc:
            assert 'byte-select' in str(exc)
        else:
            raise AssertionError('invalid byte-select wrapper admitted')
        assert not build.exists()

    captured = {}
    monkeypatch.setattr(main, 'validate_wrapper_simulation',
                        lambda **kwargs: captured.update(kwargs) or {'status': 'pass'})
    monkeypatch.setattr(sys, 'argv', ['main.py', '--validate', '-p', 'neorv32',
                                    '--wrapper-path', str(WRAPPER), '--second-memory',
                                    '--vhdl-memory-byte-select'])
    try:
        main.main()
    except SystemExit as exc:
        assert exc.code == 0
    assert captured['vhdl_memory_byte_select'] is True
    assert captured['second_memory'] is True
    assert json.loads(capsys.readouterr().out)['status'] == 'pass'


def test_selected_generated_neorv32_masked_store_readback(tmp_path):
    assert _sha(CONFIG) == '9077b2f91b1e5d154ed38bf36a9b173d4c19cc15c3b3a9529a7e9d720705efba'
    assert _sha(WRAPPER) == '64493e3971552f754a24c9d9334aef64a1d9127ef711342af9586e7f1d5fcc1c'
    assert _sha(Path('/usr/bin/ghdl')) == '6e1c1ea01a4bb1238e146d81d1f45432e04e4bd265a495f95abab17143fe179d'
    assert preflight(json.loads(CONFIG.read_text()), 'neorv32', SOURCE,
                     is_vhdl=True, generated_route=True)
    for relative, digest in SOURCES:
        assert _sha(SOURCE / relative) == digest
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) >= 12 * 1024 * 1024
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3

    instruction = tmp_path / 'instruction.hex'
    data = tmp_path / 'data.hex'
    instruction.write_text(''.join(f'{word:08X}\n' for word in INSTRUCTIONS))
    data.write_text('00000005\n')
    build = tmp_path / 'ghdl'
    result = validate_wrapper_simulation(
        'neorv32', [str(SOURCE / relative) for relative, _ in SOURCES], [],
        wrapper_path=WRAPPER, build_dir=build, second_memory=True,
        is_vhdl=True, vhdl_work_library='neorv32',
        memory_file=instruction, data_memory_file=data,
        simulation_cycles=250, vhdl_memory_byte_select=True,
    )
    (tmp_path / 'result.json').write_text(json.dumps(result, indent=2, default=str))
    assert result['status'] == 'pass', result
    rendered = (build / 'verification_top.vhd').read_text()
    assert rendered.count('BYTE_MASK_OPT_IN => true') == 2
    assert rendered.count('sel_i  =>') == 2
    assert rendered.count('core_sel      => core_sel') == 1
    assert rendered.count('data_mem_sel      => data_mem_sel') == 1
    samples = _snapshots(build / 'build/top.vcd', extra_names={'data_mem_sel[3:0]'})
    byte_writes = [s for s in samples if _active(s, 'data_mem', True, 1)]
    reads = [s for s in samples if _active(s, 'data_mem', False, 0)]
    signatures = [s for s in samples if _active(s, 'data_mem', True, 0x3C)]
    assert len(byte_writes) == len(reads) == len(signatures) == 1
    assert byte_writes[0]['data_mem_sel[3:0]'] == '0010'
    assert reads[0]['data_mem_data_in[31:0]'] == f'{5:032b}'
    assert signatures[0]['data_mem_data_out[31:0]'] == f'{5:032b}'

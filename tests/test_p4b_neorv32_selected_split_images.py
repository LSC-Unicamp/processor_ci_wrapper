"""Bounded real NEORV32 CPU test through the public VHDL split-memory harness."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path
from unittest import mock

import main
from core.hdl_process import _render_vhdl_verification_top, validate_wrapper_simulation
from core.neorv32_record_binding import SOURCES, preflight


BENCH = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
CONFIG = BENCH / 'config/cores/neorv32.json'
SOURCE = BENCH / 'cores/neorv32'
CONFIG_SHA = '9077b2f91b1e5d154ed38bf36a9b173d4c19cc15c3b3a9529a7e9d720705efba'
WRAPPER_SHA = '64493e3971552f754a24c9d9334aef64a1d9127ef711342af9586e7f1d5fcc1c'
GHDL_SHA = '6e1c1ea01a4bb1238e146d81d1f45432e04e4bd265a495f95abab17143fe179d'
TOP_SHA = '08b9ce18ae6b655025c697bc263d382780922b09eedf0f19726d4e0f2fec52dc'
MEMORY_SHA = '6860b343fbdfd45596bf18cde7c6bc8efa089d160bb90276bbe6bd4e94cce7c4'

# lw x2,0(x0); sw x2,60(x0); jal x0,0. The standard signature monitor
# accepts the store only when the data image supplies 5 at address 0.
INSTRUCTION_WORDS = (0x00002103, 0x02202E23, 0x0000006F)
DATA_WORDS = (0x00000005,)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _snapshots(vcd: Path, extra_names=()) -> list[dict[str, str]]:
    """Settled rising-edge values for the exact public top's scalar nets."""
    names = {
        'clk', 'rst_n', 'core_cyc', 'core_stb', 'core_we', 'core_addr[31:0]',
        'core_data_in[31:0]', 'core_ack', 'data_mem_cyc', 'data_mem_stb',
        'data_mem_we', 'data_mem_addr[31:0]', 'data_mem_data_in[31:0]',
        'data_mem_data_out[31:0]', 'data_mem_ack',
    }
    names.update(extra_names)
    lines = vcd.read_text().splitlines()
    stack: list[str] = []
    codes: dict[str, str] = {}
    body = 0
    for index, line in enumerate(lines):
        parts = line.split()
        if parts[:2] == ['$scope', 'module']:
            stack.append(parts[2])
        elif parts and parts[0] == '$upscope':
            stack.pop()
        elif parts and parts[0] == '$var' and stack == ['verification_tb', 'dut']:
            if parts[4] in names:
                assert parts[4] not in codes
                codes[parts[4]] = parts[3]
        elif parts and parts[0] == '$enddefinitions':
            body = index + 1
            break
    assert codes.keys() == names
    by_code = {code: name for name, code in codes.items()}
    state: dict[str, str] = {}
    samples: list[dict[str, str]] = []
    rising = False
    time_fs = 0
    for line in lines[body:]:
        if line.startswith('#'):
            if rising:
                samples.append(dict(state, _time_fs=str(time_fs)))
            rising = False
            time_fs = int(line[1:])
            continue
        if not line or line[0] == '$':
            continue
        if line[0] in 'bB':
            value, code = line[1:].split(maxsplit=1)
        else:
            value, code = line[0], line[1:]
        name = by_code.get(code)
        if name is not None:
            state[name] = value.lower()
            if name == 'clk' and value == '1':
                rising = True
    if rising:
        samples.append(dict(state, _time_fs=str(time_fs)))
    return [sample for sample in samples if sample.get('rst_n') == '1']


def _active(sample: dict[str, str], role: str, write: bool, addr: int) -> bool:
    return (sample.get(f'{role}_cyc') == '1'
            and sample.get(f'{role}_stb') == '1'
            and sample.get(f'{role}_ack') == '1'
            and sample.get(f'{role}_we') == ('1' if write else '0')
            and sample.get(f'{role}_addr[31:0]') == f'{addr:032b}')


def test_selected_image_contract_is_distinct_and_source_pinned():
    assert sha(CONFIG) == CONFIG_SHA
    assert sha(Path(main.__file__).resolve().parent / 'internal/verification_top.vhd') == TOP_SHA
    assert sha(Path(main.__file__).resolve().parent / 'internal/memory.vhd') == MEMORY_SHA
    config = json.loads(CONFIG.read_text())
    assert preflight(config, 'neorv32', SOURCE, is_vhdl=True, generated_route=True)
    assert len(SOURCES) == 20
    assert INSTRUCTION_WORDS[0] != DATA_WORDS[0]
    top = _render_vhdl_verification_top(True)
    assert top.count('MainMemory : entity work.Memory') == 1
    assert top.count('SecondMemory : entity work.Memory') == 1
    assert top.index('cyc_i  => core_cyc') < top.index('cyc_i  => data_mem_cyc')


def test_selected_real_cpu_uses_distinct_images_at_address_zero(tmp_path: Path):
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    assert sha(Path(shutil.which('ghdl') or '')) == GHDL_SHA
    assert sha(CONFIG) == CONFIG_SHA
    config = json.loads(CONFIG.read_text())
    assert preflight(config, 'neorv32', SOURCE, is_vhdl=True, generated_route=True)
    config_dir = tmp_path / 'config'
    config_dir.mkdir()
    (config_dir / 'neorv32.json').write_bytes(CONFIG.read_bytes())
    output = tmp_path / 'generated'
    with mock.patch.object(main, 'connect_interfaces', side_effect=AssertionError('authored mapping required')), \
            mock.patch.object(main, '_validate_staged_wrapper') as validator:
        main.build_wrapper(str(config_dir), 'neorv32', 10, 'unused',
                           str(SOURCE), str(output), False, False)
    assert validator.call_count == 1
    wrapper = output / 'neorv32.vhd'
    assert sha(wrapper) == WRAPPER_SHA

    instruction = tmp_path / 'instruction.hex'
    data = tmp_path / 'data.hex'
    instruction.write_text(''.join(f'{word:08X}\n' for word in INSTRUCTION_WORDS))
    data.write_text(''.join(f'{word:08X}\n' for word in DATA_WORDS))
    build = tmp_path / 'ghdl'
    result = validate_wrapper_simulation(
        'neorv32', [str(SOURCE / relative) for relative, _ in SOURCES], [],
        wrapper_path=wrapper, build_dir=build, second_memory=True,
        is_vhdl=True, vhdl_work_library='neorv32',
        memory_file=instruction, data_memory_file=data,
        simulation_cycles=200,
    )
    (tmp_path / 'result.json').write_text(json.dumps(result, indent=2, default=str))
    assert result['status'] == 'pass', result
    rendered = (build / 'verification_top.vhd').read_text()
    assert rendered.count(f'MEMORY_FILE => "{instruction.resolve()}"') == 1
    assert rendered.count(f'MEMORY_FILE => "{data.resolve()}"') == 1
    assert rendered.index(str(instruction.resolve())) < rendered.index(str(data.resolve()))
    samples = _snapshots(build / 'build/top.vcd')
    core_read = [s for s in samples if _active(s, 'core', False, 0)]
    data_read = [s for s in samples if _active(s, 'data_mem', False, 0)]
    data_write = [s for s in samples if _active(s, 'data_mem', True, 0x3C)]
    assert len(core_read) == len(data_read) == len(data_write) == 1
    assert all(s['core_data_in[31:0]'] == f'{INSTRUCTION_WORDS[0]:032b}' for s in core_read)
    assert all(s['data_mem_data_in[31:0]'] == f'{DATA_WORDS[0]:032b}' for s in data_read)
    assert all(s['data_mem_data_out[31:0]'] == f'{DATA_WORDS[0]:032b}' for s in data_write)
    (tmp_path / 'role_events.json').write_text(json.dumps({
        'config_sha256': CONFIG_SHA, 'wrapper_sha256': WRAPPER_SHA,
        'instruction_image_sha256': sha(instruction), 'data_image_sha256': sha(data),
        'vcd_sha256': sha(build / 'build/top.vcd'),
        'core_read_ack_fs': [int(s['_time_fs']) for s in core_read],
        'data_read_ack_fs': [int(s['_time_fs']) for s in data_read],
        'data_write_ack_fs': [int(s['_time_fs']) for s in data_write],
    }, indent=2) + '\n')

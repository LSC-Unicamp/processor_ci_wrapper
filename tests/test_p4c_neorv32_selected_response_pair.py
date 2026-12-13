"""Selected final-harness positive and one-word-mutant NEORV32 response pair."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import pytest

from core import hdl_process
from core.neorv32_record_binding import CONNECTIONS, GENERIC_VALUES, SOURCES, preflight as source_preflight


ROOT = Path(__file__).resolve().parents[1]
BENCH = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
SOURCE = BENCH / 'cores/neorv32'
CONFIG = BENCH / 'config/cores/neorv32.json'
WRAPPER = ROOT / 'tests/fixtures/p4c_neorv32_selected_wrapper.vhd'
PINS = {
    CONFIG: '9077b2f91b1e5d154ed38bf36a9b173d4c19cc15c3b3a9529a7e9d720705efba',
    WRAPPER: '64493e3971552f754a24c9d9334aef64a1d9127ef711342af9586e7f1d5fcc1c',
    ROOT / 'internal/memory.vhd': '6860b343fbdfd45596bf18cde7c6bc8efa089d160bb90276bbe6bd4e94cce7c4',
    ROOT / 'internal/verification_top.vhd': '08b9ce18ae6b655025c697bc263d382780922b09eedf0f19726d4e0f2fec52dc',
    ROOT / 'internal/verification_tb.vhd': '953414c1de566c3873326f3dceb982aa7e717907d4f8be9343bfdff89140d4b5',
    Path('/usr/bin/ghdl'): '6e1c1ea01a4bb1238e146d81d1f45432e04e4bd265a495f95abab17143fe179d',
}
PROGRAM = (0x00002103, 0x02202E23, 0x0000006F)
EXPECTED = (
    ('core', False, 0, PROGRAM[0]),
    ('data_mem', False, 0, 5),
    ('data_mem', True, 0x3C, 5),
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inputs() -> dict[str, str]:
    return {str(path): sha(path) for path in [*PINS, *(SOURCE / rel for rel, _ in SOURCES)]}


def preflight() -> dict:
    for path, digest in PINS.items():
        assert sha(path) == digest, path
    revision = subprocess.run(['git', '-C', str(SOURCE), 'rev-parse', 'HEAD'],
                              capture_output=True, text=True, check=True).stdout.strip()
    assert revision == '352535060d629fe2d268020e85b7959b83774581'
    assert len(SOURCES) == 20
    for relative, digest in SOURCES:
        assert sha(SOURCE / relative) == digest, relative
    config = json.loads(CONFIG.read_text())
    assert preflight_source(config)
    wrapper_text = WRAPPER.read_text()
    assert wrapper_text.count('u_processor : entity neorv32.neorv32_cpu') == 1
    generic_section = wrapper_text.split('  generic map (\n', 1)[1].split('\n  )\n  port map (', 1)[0]
    actuals = [line.strip().rstrip(',') for line in generic_section.splitlines()]
    assert actuals == [f'{key} => {str(value).lower() if isinstance(value, bool) else value}'
                       for key, value in GENERIC_VALUES.items()]
    assert len(actuals) == 47 and len(CONNECTIONS) == 13
    for key, value in CONNECTIONS.items():
        assert len(re.findall(rf'\b{re.escape(key)}\s*=>\s*{re.escape(value)}(?=[,\s])',
                              wrapper_text)) == 1, key
    return {'foundation': '9b5c5bd', 'source_revision': revision, 'input_hashes': inputs(),
            'generic_actuals': len(actuals), 'connections': len(CONNECTIONS)}


def preflight_source(config: dict) -> bool:
    return (source_preflight(config, 'neorv32', SOURCE, is_vhdl=True, generated_route=True)
            and config['files'] == [relative for relative, _ in SOURCES]
            and config['generic_map'] == GENERIC_VALUES
            and config['connections'] == CONNECTIONS)


def snapshots(vcd: Path) -> list[dict[str, str]]:
    names = {
        'clk', 'rst_n', 'core_cyc', 'core_stb', 'core_we', 'core_addr[31:0]',
        'core_data_in[31:0]', 'core_ack', 'data_mem_cyc', 'data_mem_stb',
        'data_mem_we', 'data_mem_addr[31:0]', 'data_mem_data_in[31:0]',
        'data_mem_data_out[31:0]', 'data_mem_ack',
    }
    stack: list[str] = []
    codes: dict[str, str] = {}
    lines = vcd.read_text().splitlines()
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


def relevant_events(samples: list[dict[str, str]]) -> list[dict]:
    events = []
    for sample in samples:
        for role in ('core', 'data_mem'):
            if sample.get(f'{role}_cyc') != '1' or sample.get(f'{role}_stb') != '1' or sample.get(f'{role}_ack') != '1':
                continue
            addr = int(sample[f'{role}_addr[31:0]'], 2)
            write = sample[f'{role}_we'] == '1'
            if (role, addr) not in (('core', 0), ('data_mem', 0), ('data_mem', 0x3C)):
                continue
            value = int(sample[f'{role}_{"data_out" if write else "data_in"}[31:0]'], 2)
            event = {'role': role, 'write': write, 'addr': addr, 'value': value,
                     'time_fs': int(sample['_time_fs'])}
            if not events or (events[-1]['role'], events[-1]['write'], events[-1]['addr']) != (role, write, addr):
                events.append(event)
    return events


def first_mismatch(events: list[dict]) -> dict | None:
    for index, expected in enumerate(EXPECTED):
        if index >= len(events):
            return {'index': index, 'field': 'missing', 'expected': expected, 'observed': None}
        for field, wanted in zip(('role', 'write', 'addr', 'value'), expected):
            if events[index][field] != wanted:
                return {'index': index, 'field': field, 'expected': wanted,
                        'observed': events[index][field]}
    if len(events) != len(EXPECTED):
        return {'index': len(EXPECTED), 'field': 'extra', 'expected': None,
                'observed': events[len(EXPECTED)]}
    return None


def test_source_only_contract():
    receipt = preflight()
    assert receipt['generic_actuals'] == 47
    assert EXPECTED[1] == ('data_mem', False, 0, 5)
    assert first_mismatch([dict(zip(('role', 'write', 'addr', 'value'), event))
                           for event in EXPECTED]) is None


@pytest.mark.skipif(os.environ.get('RUN_P4C_NEORV32_RESPONSE_PAIR') != '1',
                    reason='bounded GHDL pair requires Wrapper heavy slot')
def test_selected_final_harness_response_pair(tmp_path: Path):
    receipt = preflight()
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    instruction = tmp_path / 'instruction.hex'
    instruction.write_text(''.join(f'{word:08X}\n' for word in PROGRAM))
    receipt.update({'instruction_sha256': sha(instruction), 'oracle': EXPECTED, 'runs': []})
    for label, data_word in (('positive', 5), ('mutant', 6)):
        data = tmp_path / f'{label}_data.hex'
        data.write_text(f'{data_word:08X}\n')
        image_hashes_before = {str(instruction): sha(instruction), str(data): sha(data)}
        case_dir = tmp_path / label
        case_dir.mkdir()
        stage_records = []
        real_run = hdl_process._run_capture

        def capture(argv, cwd, env=None, timeout=None):
            stage_inputs = [Path(token) for token in argv if token.endswith('.vhd') and Path(token).is_file()]
            before = {str(path): sha(path) for path in stage_inputs}
            result = real_run(argv, cwd, env=env, timeout=timeout)
            after = {str(path): sha(path) for path in stage_inputs}
            stage_records.append({'argv': argv, 'returncode': result.returncode,
                                  'input_before': before, 'input_after': after,
                                  'stdout': result.stdout, 'stderr': result.stderr})
            return result

        before_inputs = inputs()
        with mock.patch.object(hdl_process, '_run_capture', side_effect=capture):
            result = hdl_process.validate_wrapper_simulation(
                'neorv32', [str(SOURCE / relative) for relative, _ in SOURCES], [],
                wrapper_path=WRAPPER, build_dir=case_dir, second_memory=True,
                is_vhdl=True, vhdl_standard='08', vhdl_work_library='neorv32',
                memory_file=instruction, data_memory_file=data,
                simulation_cycles=2000,
            )
        after_inputs = inputs()
        image_hashes_after = {str(instruction): sha(instruction), str(data): sha(data)}
        vcd = case_dir / 'build/top.vcd'
        events = relevant_events(snapshots(vcd)) if vcd.is_file() else []
        row = {'label': label, 'data_word': data_word, 'data_sha256': sha(data),
               'inputs_before': before_inputs, 'inputs_after': after_inputs,
               'image_hashes_before': image_hashes_before,
               'image_hashes_after': image_hashes_after,
               'stages': stage_records, 'result': result, 'vcd_sha256': sha(vcd) if vcd.is_file() else None,
               'events': events, 'first_mismatch': first_mismatch(events)}
        receipt['runs'].append(row)
        (tmp_path / 'checkpoint.json').write_text(json.dumps(receipt, indent=2, default=str) + '\n')
        assert before_inputs == after_inputs == receipt['input_hashes']
        assert image_hashes_before == image_hashes_after
        assert all(stage['input_before'] == stage['input_after'] for stage in stage_records)
        assert [stage['argv'][1] for stage in stage_records] == ['-i', '-i', '-m', '-r']
        if label == 'positive':
            assert result['status'] == 'pass' and result['stage'] == 'signature' and result['signature_found']
            assert row['first_mismatch'] is None, row
        else:
            assert row['first_mismatch'] == {'index': 1, 'field': 'value', 'expected': 5, 'observed': 6}
            assert result['signature_found'] is False
    first, second = receipt['runs']
    assert [(stage['argv'][1], stage['argv'][2], stage['argv'][3]) for stage in first['stages']] == [
        (stage['argv'][1], stage['argv'][2], stage['argv'][3]) for stage in second['stages']]


def test_saved_pair_receipt_is_same_identity_and_first_mismatch():
    saved = ROOT / 'docs/p4c-neorv32-selected-response-pair-2026-12-12.json'
    receipt = json.loads(saved.read_text())
    assert receipt['foundation'] == '9b5c5bd'
    assert receipt['generic_actuals'] == 47 and receipt['connections'] == 13
    positive, mutant = receipt['runs']
    assert positive['inputs_before'] == positive['inputs_after'] == receipt['input_hashes']
    assert mutant['inputs_before'] == mutant['inputs_after'] == receipt['input_hashes']
    for row in (positive, mutant):
        assert row['image_hashes_recovered_after_run'][next(
            path for path in row['image_hashes_recovered_after_run'] if path.endswith('instruction.hex'))] == receipt['instruction_sha256']
        assert all(stage['input_before'] == stage['input_after'] for stage in row['stages'])
        assert [stage['argv'][1] for stage in row['stages']] == ['-i', '-i', '-m', '-r']
        assert [stage['returncode'] for stage in row['stages'][:3]] == [0, 0, 0]
        assert [next(token for token in stage['argv'] if token.startswith('--work='))
                for stage in row['stages']] == [
                    '--work=neorv32', '--work=work', '--work=work', '--work=work']
    def normalize(argv, label):
        root = str(Path(positive['stages'][0]['argv'][4].split('=', 1)[1]).parent)
        return [token.replace(f'{root}/{label}', '<CASE>') for token in argv]
    assert [normalize(s['argv'], 'positive') for s in positive['stages']] == [
        normalize(s['argv'], 'mutant') for s in mutant['stages']]
    assert positive['first_mismatch'] is None
    assert mutant['first_mismatch'] == {'index': 1, 'field': 'value', 'expected': 5, 'observed': 6}
    assert [(e['role'], e['write'], e['addr'], e['value']) for e in positive['events']] == [
        ('core', False, 0, PROGRAM[0]), ('data_mem', False, 0, 5),
        ('data_mem', True, 0x3C, 5)]
    assert [(e['role'], e['write'], e['addr'], e['value']) for e in mutant['events']] == [
        ('core', False, 0, PROGRAM[0]), ('data_mem', False, 0, 6),
        ('data_mem', True, 0x3C, 6)]
    assert positive['result']['status'] == 'pass'
    assert positive['result']['smoke_only'] is True
    assert mutant['result']['status'] == 'runtime_error'
    assert mutant['result']['signature_found'] is False

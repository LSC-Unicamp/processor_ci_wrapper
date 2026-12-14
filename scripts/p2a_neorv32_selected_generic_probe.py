"""One-shot, test-only observation of selected NEORV32 instance generics.

The disposable CPU architecture emits its own resolved generic references at
time zero. The original sources and generated wrapper are never modified.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import shutil
import subprocess
import time
from pathlib import Path

from core.neorv32_record_binding import GENERIC_VALUES, SOURCES


SOURCE_ROOT = Path('/home/gabcro/Code/Processor_CI/RV-Bench/cores/neorv32')
CONFIG = Path('/tmp/rvbench-neorv32-selected-record-migration/config/cores/neorv32.json')
WRAPPER = Path('/tmp/neorv32-public-migration-run/generated/neorv32.vhd')
GHDL = Path('/usr/bin/ghdl')
CONFIG_SHA = '9077b2f91b1e5d154ed38bf36a9b173d4c19cc15c3b3a9529a7e9d720705efba'
WRAPPER_SHA = '64493e3971552f754a24c9d9334aef64a1d9127ef711342af9586e7f1d5fcc1c'
GHDL_SHA = '6e1c1ea01a4bb1238e146d81d1f45432e04e4bd265a495f95abab17143fe179d'
INSTANCE_PATH = ':processorci_top(rtl):u_processor@neorv32_cpu(neorv32_cpu_rtl):'
ANCHOR = '\n\nend neorv32_cpu_rtl;\n'
MARKER = 'P2A_GENERIC|'


def sha(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f'Nonregular pinned input: {path}')
    return hashlib.sha256(path.read_bytes()).hexdigest()


def selected_types(cpu: str) -> dict[str, str]:
    """Check the exact pinned 47 declaration names and VHDL type families."""
    head = cpu.split('entity neorv32_cpu is\n  generic (', 1)
    if len(head) != 2:
        raise ValueError('Pinned CPU generic clause missing')
    clause = head[1].split('\n  );', 1)[0]
    clause = re.sub(r'--[^\n]*', '', clause)
    rows = []
    for part in clause.split(';'):
        part = ' '.join(part.split())
        if not part:
            continue
        name, sep, typ = part.partition(':')
        if not sep:
            raise ValueError(f'Malformed CPU generic declaration: {part}')
        rows.append((name.strip(), typ.strip()))
    if len(rows) != 47 or tuple(name for name, _ in rows) != tuple(GENERIC_VALUES):
        raise ValueError('Pinned CPU generic names/order differ from selected map')
    kinds = {}
    for name, typ in rows:
        selected = GENERIC_VALUES[name]
        if type(selected) is bool and typ == 'boolean':
            kind = 'boolean'
        elif type(selected) is int and typ.startswith('natural'):
            kind = 'natural'
        elif (type(selected) is str and typ == 'std_ulogic_vector(31 downto 0)' and
              selected == "(others => '0')"):
            kind = 'vector32'
        else:
            raise ValueError(f'Unsupported CPU generic type or selected value: {name}: {typ}')
        kinds[name] = kind
    return kinds


def observer_process(kinds: dict[str, str]) -> str:
    lines = ['  p2a_generic_observer: process', '  begin']
    for name, kind in kinds.items():
        image = (f"boolean'image({name})" if kind == 'boolean' else
                 f"integer'image({name})" if kind == 'natural' else
                 f'to_hstring({name})')
        lines.append(
            f'    report "{MARKER}" & neorv32_cpu_rtl\'instance_name & '
            f'"|{name}|{kind}|" & {image} severity note;'
        )
    lines.extend(['    wait;', '  end process;', ''])
    return '\n'.join(lines)


def parse_reports(raw: bytes, kinds: dict[str, str]) -> dict[str, object]:
    rows = []
    for line in raw.decode(errors='replace').splitlines():
        if MARKER not in line:
            continue
        _, _, payload = line.partition(MARKER)
        parts = payload.split('|')
        if len(parts) != 4:
            raise ValueError(f'Malformed GHDL generic report: {line}')
        path, name, kind, value = (part.strip() for part in parts)
        rows.append((path, name, kind, value))
    if len(rows) != len(kinds) or [name for _, name, _, _ in rows] != list(kinds):
        raise ValueError(f'Expected 47 ordered GHDL generic reports, found {len(rows)}')
    if {path for path, _, _, _ in rows} != {INSTANCE_PATH}:
        raise ValueError(f'GHDL instance path differs: {sorted({row[0] for row in rows})}')
    observed = {}
    for _, name, kind, raw_value in rows:
        if kind != kinds[name]:
            raise ValueError(f'GHDL generic kind differs: {name}')
        if kind == 'boolean':
            if raw_value.lower() not in ('true', 'false'):
                raise ValueError(f'GHDL Boolean malformed: {name}')
            value = raw_value.lower() == 'true'
        elif kind == 'natural':
            if not re.fullmatch(r'\d+', raw_value):
                raise ValueError(f'GHDL natural malformed: {name}')
            value = int(raw_value)
        else:
            if not re.fullmatch(r'[0-9A-Fa-f]{8}', raw_value):
                raise ValueError(f'GHDL 32-bit vector malformed: {name}')
            value = raw_value.upper()
        expected = ('00000000' if kind == 'vector32' else GENERIC_VALUES[name])
        if type(value) is not type(expected) or value != expected:
            raise ValueError(f'GHDL selected generic differs: {name}: {value!r} != {expected!r}')
        observed[name] = {'kind': kind, 'value': value}
    return {'instance_path': INSTANCE_PATH, 'generics': observed}


def bytes_under(root: Path) -> int:
    return sum(path.stat().st_size for path in root.rglob('*') if path.is_file())


def run(output: Path) -> dict[str, object]:
    mem_available = next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()
                         if line.startswith('MemAvailable:'))
    tmp_free = shutil.disk_usage('/tmp').free
    if mem_available < 12 * 1024 * 1024 or tmp_free < 4 * 1024**3:
        raise ValueError('NEORV32 GHDL resource gate failed')
    if output.exists():
        raise ValueError(f'Probe output root already exists: {output}')
    if sha(CONFIG) != CONFIG_SHA or sha(WRAPPER) != WRAPPER_SHA or sha(GHDL) != GHDL_SHA:
        raise ValueError('Selected config, generated wrapper or GHDL pin changed')
    config = json.loads(CONFIG.read_bytes())
    if config.get('generic_map') != GENERIC_VALUES:
        raise ValueError('Selected authored 47 generic actuals changed')
    for relative, expected in SOURCES:
        if sha(SOURCE_ROOT / relative) != expected:
            raise ValueError(f'Original NEORV32 source pin changed: {relative}')
    cpu_relative = SOURCES[-1][0]
    original = (SOURCE_ROOT / cpu_relative).read_text()
    kinds = selected_types(original)
    if original.count(ANCHOR) != 1:
        raise ValueError('Pinned CPU architecture insertion anchor changed')
    instrumented = original.replace(ANCHOR, '\n' + observer_process(kinds) + ANCHOR)
    diff = ''.join(difflib.unified_diff(
        original.splitlines(keepends=True), instrumented.splitlines(keepends=True),
        fromfile='original/neorv32_cpu.vhd', tofile='disposable/neorv32_cpu.vhd',
    ))
    output.mkdir(parents=True)
    (output / 'observer.diff').write_text(diff)
    paths = []
    for relative, _ in SOURCES:
        target = output / 'sources' / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(instrumented.encode() if relative == cpu_relative
                           else (SOURCE_ROOT / relative).read_bytes())
        paths.append(str(target))
    disposable_wrapper = output / 'neorv32.vhd'
    shutil.copyfile(WRAPPER, disposable_wrapper)
    commands = [
        [str(GHDL), '-a', '--std=08', '--work=neorv32', *paths],
        [str(GHDL), '-a', '--std=08', '-P.', str(disposable_wrapper)],
        [str(GHDL), '-e', '--std=08', '-P.', 'processorci_top'],
        [str(GHDL), '-r', '--std=08', '-P.', 'processorci_top', '--stop-time=0ns'],
    ]
    receipt: dict[str, object] = {
        'status': 'pending', 'source_head': subprocess.run(
            ['git', '-C', str(SOURCE_ROOT), 'rev-parse', 'HEAD'],
            capture_output=True, text=True, check=True).stdout.strip(),
        'config_sha256': CONFIG_SHA, 'wrapper_sha256': WRAPPER_SHA,
        'ghdl_sha256': GHDL_SHA, 'original_cpu_sha256': SOURCES[-1][1],
        'instrumented_cpu_sha256': hashlib.sha256(instrumented.encode()).hexdigest(),
        'observer_diff_sha256': hashlib.sha256(diff.encode()).hexdigest(),
        'resource_preflight': {'mem_available_kib': mem_available, 'tmp_free_bytes': tmp_free},
        'commands': [],
    }
    for index, argv in enumerate(commands):
        metric = output / f'command-{index}.time'
        start = time.monotonic()
        result = subprocess.run(
            ['/usr/bin/time', '-f', '%e %M', '-o', str(metric), *argv],
            cwd=output, capture_output=True, timeout=90,
        )
        stdout = output / f'command-{index}.stdout'
        stderr = output / f'command-{index}.stderr'
        stdout.write_bytes(result.stdout)
        stderr.write_bytes(result.stderr)
        elapsed, rss = metric.read_text().split()[:2]
        receipt['commands'].append({
            'argv': argv, 'returncode': result.returncode,
            'elapsed_s': float(elapsed), 'peak_rss_kib': int(rss),
            'wall_s': round(time.monotonic() - start, 3),
            'stdout_sha256': sha(stdout), 'stderr_sha256': sha(stderr),
            'stdout_bytes': len(result.stdout), 'stderr_bytes': len(result.stderr),
            'scratch_bytes': bytes_under(output),
        })
        if result.returncode:
            receipt['status'] = 'failed'
            receipt['first_diagnostic'] = result.stderr.decode(errors='replace').splitlines()[:8]
            break
    else:
        try:
            observation = parse_reports(
                (output / 'command-3.stdout').read_bytes() +
                (output / 'command-3.stderr').read_bytes(), kinds,
            )
            receipt['status'] = 'observed'
            receipt['observation'] = observation
        except ValueError as error:
            receipt['status'] = 'unsupported'
            receipt['first_diagnostic'] = str(error)
    (output / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output-root', required=True, type=Path)
    args = parser.parse_args()
    result = run(args.output_root)
    print(result['status'], args.output_root / 'receipt.json')

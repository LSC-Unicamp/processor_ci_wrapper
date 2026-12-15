"""One pinned GHDL semantic XML observation of the original F03x core entity."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import f03x_checked_binding as accepted


ROOT = Path(__file__).resolve().parents[1]
RV = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
SOURCE = RV / 'cores/F03x'
OUTPUT = ROOT / 'docs/p2a-f03x-ghdl-ports-2026-12-10.json'
RV_REVISION = 'bc479527debe00bee704f16a86b2ae739114adad'
ENTITY = 'klessydra_f0_3th_core'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_head(path):
    run = subprocess.run(['git', '-C', str(path), 'rev-parse', 'HEAD'],
                         capture_output=True, text=True, timeout=10, check=True)
    return run.stdout.strip()


def check_pins():
    if git_head(RV) != RV_REVISION:
        raise ValueError('prepared RV-Bench revision differs from pin')
    if git_head(SOURCE) != accepted.SOURCE_REVISION:
        raise ValueError('F03x source revision differs from accepted pin')
    fixed = [('config', RV / 'config/cores/F03x.json', accepted.CONFIG_SHA),
             ('patch', RV / 'overlay/_repos/F03x/patches/F03x.patch', accepted.PATCH_SHA),
             ('overlay', RV / 'overlay/F03x/wrappers/F03x.vhd', accepted.OVERLAY_SHA)]
    result = {}
    for label, path, expected in fixed:
        actual = digest(path)
        if actual != expected:
            raise ValueError(f'{label} SHA-256 drift: {actual}; expected {expected}')
        result[label] = {'path': str(path), 'sha256': actual}
    sources = []
    for name, expected in accepted.SOURCE_HASHES.items():
        path = SOURCE / accepted.PREFIX / name
        actual = digest(path)
        if actual != expected:
            raise ValueError(f'source SHA-256 drift: {name}: {actual}; expected {expected}')
        sources.append({'path': str(path), 'sha256': actual})
    return result, sources


def expression(node, defaults):
    """Resolve only XML integer literals and directly named generic defaults."""
    if node is None:
        return None, None
    kind = node.get('kind')
    if kind == 'integer_literal':
        try:
            value = int(node.get('value', ''), 10)
        except ValueError:
            return None, {'kind': kind, 'value': node.get('value')}
        return value, {'kind': kind, 'value': value}
    if kind == 'simple_name':
        name = node.get('identifier')
        return defaults.get(name), {'kind': kind, 'identifier': name}
    return None, {'kind': kind, 'identifier': node.get('identifier')}


def generic_default(item):
    default = item.find('default_value')
    if default is None:
        return None, None
    candidate = default if default.get('kind') else next(iter(default), None)
    return expression(candidate, {})


def port_type(port, ids, defaults):
    subtype = port.find('subtype_indication')
    evidence = {'name': subtype.get('identifier') if subtype is not None else None,
                'width': None}
    if subtype is None:
        evidence['limit'] = 'missing subtype_indication'
        return evidence
    mark = subtype.find('subtype_type_mark') if subtype.get('kind') == 'array_subtype_definition' else subtype
    ref = mark.find('named_entity') if mark is not None else None
    declaration = ids.get(ref.get('ref')) if ref is not None else None
    name = mark.get('identifier') if mark is not None else None
    evidence['name'] = name
    if declaration is None or declaration.get('identifier') != name:
        evidence['limit'] = 'type declaration reference unresolved'
        return evidence
    evidence['origin'] = declaration.get('file')
    if 'std_logic_1164.vhdl' not in (declaration.get('file') or ''):
        evidence['limit'] = 'type origin is not IEEE std_logic_1164'
        return evidence
    if name in ('std_logic', 'std_ulogic') and subtype.get('kind') == 'simple_name':
        evidence['width'] = 1
        return evidence
    if name not in ('std_logic_vector', 'std_ulogic_vector') or subtype.get('kind') != 'array_subtype_definition':
        evidence['limit'] = 'unsupported scalar/vector subtype shape'
        return evidence
    ranges = subtype.findall('./index_constraint_list/el/range_constraint')
    if len(ranges) != 1 or ranges[0].get('kind') != 'range_expression':
        evidence['limit'] = 'no single explicit XML vector range'
        return evidence
    rng = ranges[0]
    left, left_expr = expression(rng.find('left_limit_expr'), defaults)
    right, right_expr = expression(rng.find('right_limit_expr'), defaults)
    direction = rng.get('direction')
    evidence['range'] = {'left': left_expr, 'direction': direction, 'right': right_expr,
                         'resolved_left': left, 'resolved_right': right}
    if left is None or right is None:
        evidence['limit'] = 'XML bound expression or generic default is unresolved by bounded parser'
    elif direction not in ('to', 'downto') or (direction == 'to' and left > right) or (direction == 'downto' and left < right):
        evidence['limit'] = 'XML vector range direction is inconsistent'
    else:
        evidence['width'] = abs(left - right) + 1
    return evidence


def observe(xml, top_path):
    root = ET.fromstring(xml)
    ids = {node.get('id'): node for node in root.iter() if node.get('id')}
    entities = [node for node in root.iter() if node.get('kind') == 'entity_declaration'
                and node.get('identifier') == ENTITY and Path(node.get('file', '')).resolve() == top_path]
    if len(entities) != 1:
        raise ValueError(f'expected one original {ENTITY} entity, found {len(entities)}')
    entity = entities[0]
    generics, defaults = [], {}
    for item in entity.findall('./generic_chain/el'):
        value, expr = generic_default(item)
        subtype = item.find('subtype_indication')
        row = {'name': item.get('identifier'), 'kind': item.get('kind'),
               'type': subtype.get('identifier') if subtype is not None else None,
               'default_expression': expr, 'resolved_default': value}
        generics.append(row)
        if value is not None:
            defaults[row['name']] = value
    ports = []
    for item in entity.findall('./port_chain/el'):
        ports.append({'name': item.get('identifier'), 'mode': item.get('mode'),
                      'kind': item.get('kind'), 'type': port_type(item, ids, defaults)})
    return generics, ports


def compare_ports(observed, expected):
    """Compare ordered accepted triples, reporting the first differing field."""
    first_unresolved = None
    for index in range(max(len(observed), len(expected))):
        if index >= len(observed) or index >= len(expected):
            return {'status': 'mismatch', 'first_difference': {'index': index,
                    'field': 'count', 'observed': len(observed), 'expected': len(expected)}}
        actual, wanted = observed[index], expected[index]
        for field, actual_value, expected_value in (
                ('name', actual.get('name'), wanted[0]),
                ('direction', actual.get('mode'), wanted[1]),
                ('width', actual.get('type', {}).get('width'), wanted[2])):
            if field == 'width' and actual_value is None:
                if first_unresolved is None:
                    first_unresolved = {'index': index, 'port': actual.get('name'), 'field': field,
                                        'reason': actual.get('type', {}).get('limit', 'width absent from XML observation')}
                continue
            if actual_value != expected_value:
                return {'status': 'mismatch', 'first_difference':
                        {'index': index, 'port': wanted[0], 'field': field,
                         'observed': actual_value, 'expected': expected_value}}
    if first_unresolved is not None:
        return {'status': 'partial/unresolved', 'first_difference': None,
                'first_unresolved': first_unresolved}
    return {'status': 'matched', 'first_difference': None, 'first_unresolved': None}


def main():
    report = {'scope': 'P2-A original F03x GHDL semantic XML port observation',
              'status': 'unavailable', 'rv_bench_revision': RV_REVISION,
              'source_revision': accepted.SOURCE_REVISION,
              'entity': ENTITY, 'comparison': {'status': 'unavailable'},
              'role_provenance': 'accepted core.f03x_checked_binding.ROWS metadata; XML supplies no roles',
              'limits': ['No protocol, physical storage, ISA behavior, binding change, or P2-A/M2/P4-C/CFG-02 closure is established.']}
    try:
        fixed, sources = check_pins()
        report.update({'pin_status': 'verified', 'fixed_inputs': fixed, 'sources': sources})
        argv = ['ghdl', 'file-to-xml', '--std=08', *[row['path'] for row in sources]]
        report['tool_argv'] = argv
        version = subprocess.run(['ghdl', '--version'], capture_output=True,
                                 text=True, timeout=10, check=True)
        report['tool_version'] = version.stdout.splitlines()[0]
        with tempfile.TemporaryDirectory(prefix='p2a-f03x-xml-') as cwd:
            run = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=60)
        report['tool_exit_code'] = run.returncode
        report['tool_diagnostic'] = run.stderr.strip()[:1000]
        if run.returncode:
            raise ValueError(f'GHDL file-to-xml exited {run.returncode}')
        generics, ports = observe(run.stdout, Path(sources[3]['path']))
        report['generics'] = generics
        report['ports'] = ports
        report['port_count'] = len(ports)
        report['accepted_port_count'] = len(accepted.ROWS)
        report['accepted_roles'] = [{'name': row[0], 'role': row[3]} for row in accepted.ROWS]
        report['comparison'] = compare_ports(ports, accepted.ROWS)
        report['status'] = report['comparison']['status']
        if any(p['type'].get('limit') for p in ports):
            report['limits'].append('Some XML type or range evidence is unresolved; see per-port limit.')
    except (OSError, ValueError, KeyError, ET.ParseError, subprocess.CalledProcessError,
            subprocess.TimeoutExpired) as exc:
        report['reason'] = str(exc)[:1000]
    OUTPUT.write_text(json.dumps(report, indent=2) + '\n')
    print(f"{report['status']}: {OUTPUT}")


if __name__ == '__main__':
    main()

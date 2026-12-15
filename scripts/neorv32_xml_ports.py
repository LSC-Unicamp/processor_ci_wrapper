"""One pinned, read-only GHDL XML observation of the original NEORV32 CPU entity."""

import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / 'docs/legacy-wrapper-effective-input-baseline.json'
DRIFT = ROOT / 'docs/cfg02-wrapper-neorv32-final-drift.json'
OUTPUT = ROOT / 'docs/p2a-neorv32-xml-ports-2026-12-10.json'
SOURCE_REV = '352535060d629fe2d268020e85b7959b83774581'
PREPARED_REV = 'bc479527debe00bee704f16a86b2ae739114adad'
EXPECTED = {
    'bus_req_t': [('meta', 5), ('addr', 32), ('data', 32), ('ben', 4),
                  ('stb', 1), ('rw', 1), ('amo', 1), ('amoop', 4),
                  ('burst', 1), ('lock', 1), ('fence', 1)],
    'bus_rsp_t': [('ack', 1), ('err', 1), ('data', 32)],
}
ROLES = {'ibus_req_o': 'instruction_request', 'ibus_rsp_i': 'instruction_response',
         'dbus_req_o': 'data_request', 'dbus_rsp_i': 'data_response'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(repo, *args):
    return subprocess.run(['git', '-C', str(repo), *args], check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


def ref(node, ids):
    named = node.find('named_entity') if node is not None else None
    return ids.get(named.get('ref')) if named is not None else None


def type_mark(node, ids):
    if node is None:
        raise ValueError('missing subtype indication')
    mark = node.find('subtype_type_mark') if node.get('kind') == 'array_subtype_definition' else node
    decl = ref(mark, ids)
    if decl is None or decl.get('identifier') != mark.get('identifier'):
        raise ValueError('type declaration reference is unresolved')
    return mark.get('identifier'), decl


def ieee_type(node, ids):
    name, decl = type_mark(node, ids)
    if 'std_logic_1164.vhdl' not in decl.get('file', ''):
        raise ValueError('type origin is not IEEE std_logic_1164')
    if name == 'std_ulogic' and node.get('kind') == 'simple_name':
        return name, 1
    if name != 'std_ulogic_vector' or node.get('kind') != 'array_subtype_definition':
        raise ValueError('type is not supported IEEE std_ulogic scalar/vector')
    ranges = node.findall('./index_constraint_list/el/range_constraint')
    if len(ranges) != 1 or ranges[0].get('kind') != 'range_expression':
        raise ValueError('vector has no single explicit XML range')
    rng = ranges[0]
    left, right = rng.find('left_limit_expr'), rng.find('right_limit_expr')
    if left is None or right is None or left.get('kind') != 'integer_literal' or right.get('kind') != 'integer_literal':
        raise ValueError('vector bounds are not XML integer literals')
    a, b = int(left.get('value')), int(right.get('value'))
    direction = rng.get('direction')
    if direction not in ('to', 'downto') or (direction == 'to' and a > b) or (direction == 'downto' and a < b):
        raise ValueError('vector range direction is inconsistent')
    return name, abs(a - b) + 1


def parse_record(port, ids, package):
    subtype = port.find('subtype_indication')
    name, decl = type_mark(subtype, ids)
    definition = decl.find('type_definition')
    typeref = port.find('type')
    if (name not in EXPECTED or definition is None or definition.get('kind') != 'record_type_definition'
            or typeref is None or typeref.get('ref') != definition.get('id')):
        raise ValueError('port does not link directly to expected record declaration')
    if Path(decl.get('file', '')).resolve() != package:
        raise ValueError('record declaration source origin differs from pinned package')
    members = []
    for item in definition.findall('./elements_declaration_list/el'):
        if item.get('kind') != 'element_declaration' or not item.get('identifier'):
            raise ValueError('record member declaration is unsupported')
        typ, width = ieee_type(item.find('subtype_indication'), ids)
        members.append({'name': item.get('identifier'), 'type': typ, 'width': width})
    if not members:
        raise ValueError('record declaration has no members')
    return name, members


def observe(xml, sources):
    root = ET.fromstring(xml)
    ids = {n.get('id'): n for n in root.iter() if n.get('id')}
    top_path = Path(sources[-1]['path'])
    package = Path(sources[0]['path'])
    entities = [n for n in root.iter() if n.get('kind') == 'entity_declaration'
                and n.get('identifier') == 'neorv32_cpu'
                and Path(n.get('file', '')).resolve() == top_path]
    if len(entities) != 1:
        raise ValueError(f'expected one pinned neorv32_cpu entity, found {len(entities)}')
    entity = entities[0]
    generics = []
    for item in entity.findall('./generic_chain/el'):
        if item.get('kind') != 'interface_constant_declaration' or not item.get('identifier'):
            raise ValueError('unsupported generic declaration in XML')
        subtype = item.find('subtype_indication')
        generic_type = subtype.get('identifier') if subtype is not None else None
        generic = {'name': item.get('identifier'), 'type': generic_type,
                   'type_status': 'observed' if generic_type else 'unknown'}
        if not generic_type:
            generic['reason'] = 'Bounded parser cannot resolve this generic subtype from its XML node.'
        generics.append(generic)
    if not generics:
        raise ValueError('expected CPU generic declarations absent from XML')
    ports, discrepancies, unknown = [], [], []
    for item in entity.findall('./port_chain/el'):
        name, mode = item.get('identifier'), item.get('mode')
        if item.get('kind') != 'interface_signal_declaration' or not name or mode not in ('in', 'out'):
            raise ValueError('unsupported original port declaration')
        p = {'name': name, 'mode': mode, 'role': ROLES.get(name, 'other')}
        if name in ROLES:
            expected_type = 'bus_req_t' if name.endswith('req_o') else 'bus_rsp_t'
            expected_mode = 'out' if name.endswith('req_o') else 'in'
            if mode != expected_mode:
                discrepancies.append(f'{name}: XML mode {mode} differs from reviewed {expected_mode}')
            try:
                typ, members = parse_record(item, ids, package)
                p.update({'type': typ, 'members': members, 'status': 'observed'})
                if typ != expected_type:
                    discrepancies.append(f'{name}: XML type {typ} differs from reviewed {expected_type}')
                pairs = [(m['name'], m['width']) for m in members]
                if pairs != EXPECTED[expected_type]:
                    discrepancies.append(f'{name}: XML record members/widths differ from accepted source report')
            except (ValueError, TypeError) as exc:
                p.update({'type': None, 'members': None, 'status': 'unsupported', 'reason': str(exc)})
                unknown.append(f'{name}: {exc}')
        else:
            try:
                typ, width = ieee_type(item.find('subtype_indication'), ids)
                p.update({'type': typ, 'width': width, 'status': 'observed'})
            except (ValueError, TypeError) as exc:
                subtype = item.find('subtype_indication')
                p.update({'type': subtype.get('identifier') if subtype is not None else None,
                          'width': None, 'status': 'unknown', 'reason': str(exc)})
                unknown.append(f'{name}: {exc}')
        ports.append(p)
    if set(ROLES) - {p['name'] for p in ports} or not {'clk_i', 'rstn_i'} <= {p['name'] for p in ports}:
        raise ValueError('expected native bus or clock/reset ports absent from original entity')
    for name in ('clk_i', 'rstn_i'):
        p = next(p for p in ports if p['name'] == name)
        if (p['mode'], p.get('type'), p.get('width')) != ('in', 'std_ulogic', 1):
            discrepancies.append(f'{name}: XML scalar clock/reset declaration differs from reviewed source report')
    return {'entity': {'name': 'neorv32_cpu', 'source': str(top_path)},
            'generics': {'declarations': generics, 'selection_status': 'unknown',
                         'reason': 'Authored config omits generic_map; XML declarations do not select values.'},
            'ports': ports, 'cross_check': {'status': 'match' if not discrepancies else 'discrepancy',
                                           'discrepancies': discrepancies},
            'unsupported_or_unknown': unknown}


def main():
    result = {'scope': 'P2-A pinned original NEORV32 VHDL entity XML observation',
              'status': 'unavailable', 'source_revision': SOURCE_REV,
              'prepared_revision': PREPARED_REV, 'protocol': 'native/custom',
              'physical_backing': 'unknown', 'generic_selection_status': 'unknown',
              'p2a_m2_status': 'open',
              'limitations': ['No generated-wrapper binding or runtime response was observed.',
                              'No physical memory arrangement or CFG-02 executable equality is established.']}
    try:
        case = json.loads(BASELINE.read_text())['configs']['neorv32']
        drift = json.loads(DRIFT.read_text())
        source_root = Path(case['source_root'])
        prepared_root = source_root.parents[1]
        if git(source_root, 'rev-parse', 'HEAD').decode().strip() != SOURCE_REV:
            raise ValueError('source checkout revision differs from saved pin')
        if git(prepared_root, 'rev-parse', 'HEAD').decode().strip() != PREPARED_REV:
            raise ValueError('prepared checkout revision differs from saved pin')
        if drift['source_revision'] != SOURCE_REV or drift['source_count'] != 20:
            raise ValueError('saved drift source revision/count differs')
        if case['selected_top'] != 'neorv32_cpu' or len(case['wrapper_selected_rtl']) != 20:
            raise ValueError('saved selected top/source count differs')
        config = Path(case['config_path'])
        config_bytes = config.read_bytes()
        if sha(config_bytes) != case['config_sha256'] or sha(config_bytes) != drift['config_sha256']:
            raise ValueError('config bytes differ from saved SHA-256 pin')
        if git(prepared_root, 'show', f'{PREPARED_REV}:config/cores/neorv32.json') != config_bytes:
            raise ValueError('config bytes differ from prepared revision blob')
        sources = []
        for rel in case['wrapper_selected_rtl']:
            path = source_root / rel
            content = path.read_bytes()
            if git(source_root, 'show', f'{SOURCE_REV}:{rel}') != content:
                raise ValueError(f'source bytes differ from pinned blob: {rel}')
            sources.append({'path': str(path.resolve()), 'sha256': sha(content)})
        if sources[0]['sha256'] != '16440c28c8d9f2757416d5d6ac78b60b752241a551c90a64cb9fa8629b310b8c' or sources[-1]['sha256'] != '2a87a5b55fad502828ba0d20e27629890c9814681223922d9ff1f04b1f3f8ee0':
            raise ValueError('package or CPU top differs from saved SHA-256 pin')
        result['source_order_and_hashes'] = sources
        result['config_sha256'] = sha(config_bytes)
        result['pin_status'] = 'verified'
        argv = ['ghdl', 'file-to-xml', '--std=08', '--work=neorv32', *[s['path'] for s in sources]]
        result['tool_argv'] = argv
        version = subprocess.run(['ghdl', '--version'], check=True, capture_output=True, text=True, timeout=10)
        result['tool_version'] = version.stdout.splitlines()[0]
        with tempfile.TemporaryDirectory(prefix='p2a-neorv32-xml-') as cwd:
            run = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=120)
        result['tool_exit_code'] = run.returncode
        if run.returncode:
            raise ValueError(f'GHDL XML exited {run.returncode}: {run.stderr.strip()[:1000]}')
        result.update(observe(run.stdout, sources))
        result['status'] = ('observed' if result['cross_check']['status'] == 'match'
                            and not any(p['status'] != 'observed' for p in result['ports']) else 'partial')
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError, subprocess.TimeoutExpired, ET.ParseError) as exc:
        result['reason'] = str(exc)
    OUTPUT.write_text(json.dumps(result, indent=2) + '\n')
    print(f"{result['status']}: {OUTPUT}")


if __name__ == '__main__':
    main()

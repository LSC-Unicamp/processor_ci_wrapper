"""One bounded follow-up to the pinned NEORV32 entity XML observation."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

from p2a_neorv32_xml_ports import ROOT, BASELINE, DRIFT, SOURCE_REV, PREPARED_REV, git, ieee_type, type_mark, ref

ORIGINAL = ROOT / 'docs/p2a-neorv32-xml-ports-2026-12-10.json'
OUTPUT = ROOT / 'docs/p2a-neorv32-xml-type-followup-2026-12-10.json'
EXPECTED_GENERICS = {
    'hart_id': ('natural', (0, 1023)),
    'vendor_id': ('std_ulogic_vector', (31, 0)),
    'boot_addr': ('std_ulogic_vector', (31, 0)),
    'debug_park_addr': ('std_ulogic_vector', (31, 0)),
    'debug_exc_addr': ('std_ulogic_vector', (31, 0)),
    'cpu_rf_arch_sel': ('natural', (0, 3)),
    'pmp_num_regions': ('natural', (0, 16)),
    'hpm_num_cnts': ('natural', (0, 13)),
    'hpm_cnt_width': ('natural', (0, 64)),
    'num_hw_triggers': ('natural', (0, 16)),
}
TRACE = [
    ('valid', 1), ('order', 32), ('insn', 32), ('trap', 1), ('halt', 1),
    ('intr', 1), ('mode', 2), ('ixl', 2), ('debug', 1), ('compr', 1),
    ('delta', 1), ('rs1_addr', 5), ('rs2_addr', 5), ('rs1_rdata', 32),
    ('rs2_rdata', 32), ('rd_addr', 5), ('rd_rdata', 32), ('pc_rdata', 32),
    ('pc_wdata', 32), ('csr_addr', 12), ('csr_rdata', 32), ('csr_wdata', 32),
    ('mem_addr', 32), ('mem_rmask', 4), ('mem_wmask', 4),
    ('mem_rdata', 32), ('mem_wdata', 32),
]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def compare_pins(saved, baseline, drift, source_bytes, config_bytes):
    """Pure, strict preflight comparator; no subprocess or filesystem access."""
    case = baseline['configs']['neorv32']
    pins = saved['source_order_and_hashes']
    if (saved.get('pin_status') != 'verified' or saved.get('source_revision') != SOURCE_REV
            or saved.get('prepared_revision') != PREPARED_REV
            or drift.get('source_revision') != SOURCE_REV or drift.get('source_count') != 20
            or case.get('selected_top') != 'neorv32_cpu'
            or len(case.get('wrapper_selected_rtl', [])) != 20 or len(pins) != 20
            or len(source_bytes) != 20):
        raise ValueError('missing or changed saved source pins')
    if not (digest(config_bytes) == case.get('config_sha256') == drift.get('config_sha256')
            == saved.get('config_sha256')):
        raise ValueError('config pin differs')
    for rel, pin, data in zip(case['wrapper_selected_rtl'], pins, source_bytes):
        if not pin.get('path', '').endswith('/' + rel) or digest(data) != pin.get('sha256'):
            raise ValueError('source order or SHA-256 pin differs: ' + rel)
    generics = saved.get('generics', {}).get('declarations', [])
    unknown = {g['name'] for g in generics if g.get('type_status') == 'unknown'}
    if len(generics) != 47 or unknown != set(EXPECTED_GENERICS):
        raise ValueError('saved generic observations differ')
    for generic in generics:
        if generic['name'] in EXPECTED_GENERICS:
            if generic.get('type') is not None or generic.get('type_status') != 'unknown':
                raise ValueError('saved unresolved subtype observation differs')
        elif (generic.get('type_status') != 'observed' or generic.get('type') !=
              ('natural' if generic['name'] == 'pmp_min_granularity' else 'boolean')):
            raise ValueError('saved resolved subtype observation differs')
    trace = [p for p in saved.get('ports', []) if p.get('name') == 'trace_o']
    if len(trace) != 1 or any(trace[0].get(k) != v for k, v in
                             {'mode': 'out', 'type': 'trace_port_t', 'status': 'unknown'}.items()):
        raise ValueError('saved trace observation differs')
    return True


def location(node):
    return {'file': node.get('file'), 'line': node.get('line'), 'column': node.get('col'),
            'xml_id': node.get('id'), 'xml_kind': node.get('kind')}


def range_of(node):
    ranges = node.findall('./index_constraint_list/el/range_constraint')
    if not ranges:
        ranges = node.findall('./range_constraint')
    if len(ranges) != 1:
        raise ValueError('one explicit XML range not found')
    rng = ranges[0]
    left, right = rng.find('left_limit_expr'), rng.find('right_limit_expr')
    if left is None or right is None or left.get('kind') != 'integer_literal' or right.get('kind') != 'integer_literal':
        raise ValueError('range bounds are not XML integer literals')
    return (int(left.get('value')), int(right.get('value'))), rng.get('direction')


def inspect_xml(xml, saved):
    root = ET.fromstring(xml)
    ids = {n.get('id'): n for n in root.iter() if n.get('id')}
    top = Path(saved['source_order_and_hashes'][-1]['path']).resolve()
    package = Path(saved['source_order_and_hashes'][0]['path']).resolve()
    entities = [n for n in root.iter() if n.get('kind') == 'entity_declaration'
                and n.get('identifier') == 'neorv32_cpu'
                and Path(n.get('file', '')).resolve() == top]
    if len(entities) != 1:
        raise ValueError('pinned CPU entity absent or duplicated')
    entity = entities[0]
    generics = []
    nodes = {n.get('identifier'): n for n in entity.findall('./generic_chain/el')}
    for name, (want_type, want_range) in EXPECTED_GENERICS.items():
        item = nodes.get(name)
        row = {'name': name, 'status': 'unsupported'}
        try:
            if item is None or item.get('kind') != 'interface_constant_declaration':
                raise ValueError('generic XML declaration missing')
            subtype = item.find('subtype_indication')
            if subtype is None:
                raise ValueError('generic XML subtype missing')
            if subtype.get('kind') == 'integer_subtype_definition':
                type_node = subtype.find('subtype_type_mark')
                decl = ref(type_node, ids)
                if type_node is None or decl is None or type_node.get('identifier') != 'natural':
                    raise ValueError('constrained natural XML type reference unresolved')
                mark = type_node.get('identifier')
                if decl.get('kind') != 'subtype_declaration' or decl.get('file') != '*std_standard*':
                    raise ValueError('natural type origin differs from standard package')
            else:
                mark, decl = type_mark(subtype, ids)
                if 'std_logic_1164.vhdl' not in decl.get('file', ''):
                    raise ValueError('vector type origin differs from IEEE std_logic_1164')
            if mark != want_type:
                raise ValueError('XML subtype differs from pinned source declaration')
            if Path(item.get('file', '')).resolve() != top or Path(subtype.get('file', '')).resolve() != top:
                raise ValueError('generic XML source differs from pinned CPU')
            bounds, direction = range_of(subtype)
            if bounds != want_range or direction != ('downto' if want_type.endswith('vector') else 'to'):
                raise ValueError('XML range differs from pinned source declaration')
            row.update(status='observed', type=mark, bounds=list(bounds), direction=direction,
                       xml={'declaration': location(item), 'subtype': location(subtype),
                            'type_origin': location(decl)},
                       source={'file': str(top), 'line': item.get('line')})
        except (ValueError, TypeError) as exc:
            row['reason'] = str(exc)
        generics.append(row)
    ports = {n.get('identifier'): n for n in entity.findall('./port_chain/el')}
    port = ports.get('trace_o')
    trace = {'name': 'trace_o', 'status': 'unsupported'}
    try:
        if port is None or port.get('mode') != 'out':
            raise ValueError('trace_o XML output declaration missing')
        subtype = port.find('subtype_indication')
        mark, decl = type_mark(subtype, ids)
        definition = decl.find('type_definition')
        typeref = port.find('type')
        if (mark != 'trace_port_t' or Path(decl.get('file', '')).resolve() != package
                or definition is None or definition.get('kind') != 'record_type_definition'
                or typeref is None or typeref.get('ref') != definition.get('id')):
            raise ValueError('trace port does not link to pinned package record')
        members = []
        for member in definition.findall('./elements_declaration_list/el'):
            typ, width = ieee_type(member.find('subtype_indication'), ids)
            members.append({'name': member.get('identifier'), 'type': typ, 'width': width,
                            'xml': location(member), 'source': {'file': str(package), 'line': member.get('line')}})
        if [(m['name'], m['width']) for m in members] != TRACE:
            raise ValueError('trace record layout differs from pinned source')
        trace.update(status='observed', type=mark, members=members,
                     xml={'port': location(port), 'type_origin': location(decl),
                          'record_definition': location(definition)},
                     source={'port_file': str(top), 'port_line': port.get('line'),
                             'type_file': str(package), 'type_line': decl.get('line')})
    except (ValueError, TypeError) as exc:
        trace['reason'] = str(exc)
    return {'generics': generics, 'trace_o': trace,
            'counts': {'generic_observed': sum(g['status'] == 'observed' for g in generics),
                       'generic_unsupported': sum(g['status'] != 'observed' for g in generics),
                       'trace_observed': int(trace['status'] == 'observed'),
                       'trace_unsupported': int(trace['status'] != 'observed')}}


def run_once():
    result = {'scope': 'P2-A pinned NEORV32 subtype and trace declaration follow-up',
              'status': 'unavailable', 'source_revision': SOURCE_REV,
              'prepared_revision': PREPARED_REV, 'tool_attempts': 0,
              'generic_selection_status': 'unknown', 'physical_backing': 'unknown',
              'p2a_m2_status': 'open',
              'limitations': ['Generic declarations do not select values or validate defaults.',
                              'No typed binding, runtime protocol, physical RAM, or CFG-02 equality is inferred.']}
    try:
        saved = json.loads(ORIGINAL.read_text())
        baseline = json.loads(BASELINE.read_text())
        drift = json.loads(DRIFT.read_text())
        result['saved_report'] = {'path': str(ORIGINAL), 'sha256': digest(ORIGINAL.read_bytes())}
        result['saved_drift'] = {'path': str(DRIFT), 'sha256': digest(DRIFT.read_bytes())}
        if digest(BASELINE.read_bytes()) != drift['evidence']['legacy_report']['sha256']:
            raise ValueError('saved baseline report pin differs')
        case = baseline['configs']['neorv32']
        source_root = Path(case['source_root'])
        prepared_root = source_root.parents[1]
        if git(source_root, 'rev-parse', 'HEAD').decode().strip() != SOURCE_REV:
            raise ValueError('source revision pin differs')
        if git(prepared_root, 'rev-parse', 'HEAD').decode().strip() != PREPARED_REV:
            raise ValueError('prepared revision pin differs')
        config_bytes = Path(case['config_path']).read_bytes()
        source_bytes = [(source_root / rel).read_bytes() for rel in case['wrapper_selected_rtl']]
        compare_pins(saved, baseline, drift, source_bytes, config_bytes)
        if git(prepared_root, 'show', f'{PREPARED_REV}:config/cores/neorv32.json') != config_bytes:
            raise ValueError('prepared config blob differs')
        for rel, data in zip(case['wrapper_selected_rtl'], source_bytes):
            if git(source_root, 'show', f'{SOURCE_REV}:{rel}') != data:
                raise ValueError('pinned source blob differs: ' + rel)
        result['pin_status'] = 'verified'
        result['config_sha256'] = digest(config_bytes)
        result['source_order_and_hashes'] = saved['source_order_and_hashes']
        argv = saved['tool_argv']
        if argv != ['ghdl', 'file-to-xml', '--std=08', '--work=neorv32',
                    *[p['path'] for p in saved['source_order_and_hashes']]]:
            raise ValueError('saved XML argv differs')
        result['tool_argv'] = argv
        with tempfile.TemporaryDirectory(prefix='p2a-neorv32-types-') as cwd:
            result['tool_attempts'] = 1
            completed = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=120)
        result['tool_exit_code'] = completed.returncode
        if completed.returncode:
            raise ValueError('GHDL XML failed: ' + completed.stderr.strip()[:1000])
        capture = os.environ.get('P2A_NEORV32_XML_CAPTURE')
        if capture:
            Path(capture).write_text(completed.stdout)
        result['xml_sha256'] = digest(completed.stdout.encode())
        result.update(inspect_xml(completed.stdout, saved))
        result['status'] = 'observed' if result['counts']['generic_unsupported'] == 0 and result['counts']['trace_unsupported'] == 0 else 'partial'
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError,
            subprocess.TimeoutExpired, ET.ParseError) as exc:
        result['reason'] = str(exc)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
                mode='w', encoding='utf-8', dir=OUTPUT.parent,
                prefix=f'.{OUTPUT.name}.', suffix='.tmp', delete=False) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(json.dumps(result, indent=2) + '\n')
        os.replace(temporary_path, OUTPUT)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return result


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv not in ([], ['--authorized-rerun']):
        print('usage: p2a_neorv32_xml_type_followup.py [--authorized-rerun]', file=sys.stderr)
        return 2
    if OUTPUT.exists() and argv != ['--authorized-rerun']:
        print(f'report already exists: {OUTPUT}; rerun requires --authorized-rerun', file=sys.stderr)
        return 2
    result = run_once()
    print(result['status'])
    return 0 if result['status'] in ('observed', 'partial') else 1


if __name__ == '__main__':
    raise SystemExit(main())

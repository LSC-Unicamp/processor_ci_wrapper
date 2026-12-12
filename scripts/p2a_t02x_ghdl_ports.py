"""One pinned GHDL semantic XML observation of the original T02x core entity."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


ROOT = Path(__file__).resolve().parents[1]
RV = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
SOURCE = RV / 'cores/T02x'
OUTPUT = ROOT / 'docs/p2a-t02x-ghdl-ports-2026-12-12.json'
RV_REVISION = 'bc479527debe00bee704f16a86b2ae739114adad'
ENTITY = 'klessydra_t0_2th_core'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_head(path):
    run = subprocess.run(['git', '-C', str(path), 'rev-parse', 'HEAD'],
                         capture_output=True, text=True, timeout=10, check=True)
    return run.stdout.strip()


SOURCE_REVISION = '9eee6d732b2fd023d5fc3b99d77a9c500b0d2750'
CONFIG_SHA = 'b173d5524e956838690ca75a16f5186d634a98f98bfb09b896db4f1b97478c1d'
PATCH_SHA = 'f10e179c5fcb6610027e3abe352b3a58a85b8ef8e9061c2d1bdee5286242c4ad'
OVERLAY_SHA = '446e8e314b4da429c91f0427bcfa731da52448e19c8209dbe4a3b34fe5e9fa0f'
PREFIX = 'klessydra-t0-2th'
SELECTED = (
    'PKG_RiscV_Klessydra_thread_parameters.vhd',
    'PKG_RiscV_Klessydra.vhd',
    'STR-Klessydra_top.vhd',
    'RTL-Processing_Pipeline.vhd',
    'RTL-Program_Counter_unit.vhd',
    'RTL-CSR_Unit.vhd',
    'RTL-Debug_Unit.vhd',
)
# Original top declarations also preserved in the saved generated-wrapper component.
EXPECTED = (
    ('clk_i', 'in', 1), ('clock_en_i', 'in', 1), ('rst_ni', 'in', 1),
    ('test_en_i', 'in', 1), ('boot_addr_i', 'in', 32),
    ('core_id_i', 'in', 4), ('cluster_id_i', 'in', 6),
    ('instr_req_o', 'out', 1), ('instr_gnt_i', 'in', 1),
    ('instr_rvalid_i', 'in', 1), ('instr_addr_o', 'out', 32),
    ('instr_rdata_i', 'in', 32), ('data_req_o', 'out', 1),
    ('data_gnt_i', 'in', 1), ('data_rvalid_i', 'in', 1),
    ('data_we_o', 'out', 1), ('data_be_o', 'out', 4),
    ('data_addr_o', 'out', 32), ('data_wdata_o', 'out', 32),
    ('data_rdata_i', 'in', 32), ('data_err_i', 'in', 1),
    ('irq_i', 'in', 1), ('irq_id_i', 'in', 5),
    ('irq_ack_o', 'out', 1), ('irq_id_o', 'out', 5),
    ('irq_sec_i', 'in', 1), ('sec_lvl_o', 'out', 1),
    ('debug_req_i', 'in', 1), ('debug_gnt_o', 'out', 1),
    ('debug_rvalid_o', 'out', 1), ('debug_addr_i', 'in', 15),
    ('debug_we_i', 'in', 1), ('debug_wdata_i', 'in', 32),
    ('debug_rdata_o', 'out', 32), ('debug_halted_o', 'out', 1),
    ('debug_halt_i', 'in', 1), ('debug_resume_i', 'in', 1),
    ('fetch_enable_i', 'in', 1), ('core_busy_o', 'out', 1),
    ('ext_perf_counters_i', 'in', 2),
)


def check_pins():
    if git_head(RV) != RV_REVISION or git_head(SOURCE) != SOURCE_REVISION:
        raise ValueError('RV-Bench or T02x source revision differs from accepted pin')
    dirty = subprocess.run(['git', '-C', str(SOURCE), 'status', '--porcelain'],
                           capture_output=True, text=True, check=True, timeout=10)
    if dirty.stdout.strip():
        raise ValueError('T02x source checkout is dirty')
    fixed = {}
    for label, relative, expected in (
        ('config', 'config/cores/T02x.json', CONFIG_SHA),
        ('patch', 'overlay/_repos/T02x/patches/T02x.patch', PATCH_SHA),
        ('overlay', 'overlay/T02x/wrappers/T02x.vhd', OVERLAY_SHA)):
        path = RV / relative
        actual = digest(path)
        if actual != expected:
            raise ValueError(f'{label} SHA-256 drift: {actual}; expected {expected}')
        fixed[label] = {'path': str(path), 'sha256': actual}
    job = json.loads((ROOT / 'docs/cfg02-wrapper-klessydra-main-actual-jobs.json').read_text())['cases']['T02x']
    baseline = json.loads((ROOT / 'docs/legacy-wrapper-effective-input-baseline.json').read_text())['configs']['T02x']
    ordered = [f'{PREFIX}/{name}' for name in SELECTED]
    if job['selected_files'] != ordered or baseline['wrapper_selected_rtl'] != ordered:
        raise ValueError('selected seven-source order differs from saved job or baseline')
    if job['source_revision'] != SOURCE_REVISION or job['config_sha256'] != CONFIG_SHA or job['patch_sha256'] != PATCH_SHA or job['selected_vhdl_generic_map'] != {'PIPELINED_WISHBONE': True}:
        raise ValueError('saved job pin differs')
    if job['overlay_sha256'] is not None or job['wrapper_selection'] != 'generated' or baseline['raw_field_states']['generic_map'] != 'omitted':
        raise ValueError('saved generated-wrapper selection differs')
    sources = [{'path': str(SOURCE / relative), 'sha256': digest(SOURCE / relative)}
               for relative in ordered]
    return fixed, sources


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


ROLE_GROUPS = {
    'clock_reset_control': ['clk_i', 'clock_en_i', 'rst_ni', 'test_en_i', 'fetch_enable_i'],
    'instruction': ['instr_req_o', 'instr_gnt_i', 'instr_rvalid_i',
                    'instr_addr_o', 'instr_rdata_i'],
    'data': ['data_req_o', 'data_gnt_i', 'data_rvalid_i', 'data_we_o',
             'data_be_o', 'data_addr_o', 'data_wdata_o', 'data_rdata_i', 'data_err_i'],
}
GENERIC_DEFAULTS = {'N_EXT_PERF_COUNTERS': 0, 'INSTR_RDATA_WIDTH': 32,
                    'N_HWLP': 2, 'N_HWLP_BITS': 4}


def compare_generics(observed):
    if [g['name'].upper() for g in observed] != list(GENERIC_DEFAULTS):
        return {'status': 'mismatch', 'reason': 'generic names/order differ'}
    unresolved = [g['name'] for g in observed if g['resolved_default'] is None]
    wrong = [g['name'] for g in observed if g['resolved_default'] is not None
             and g['resolved_default'] != GENERIC_DEFAULTS[g['name'].upper()]]
    if wrong:
        return {'status': 'mismatch', 'reason': 'generic default differs', 'names': wrong}
    return {'status': 'partial/unresolved' if unresolved else 'matched',
            'unresolved': unresolved}


def main():
    if OUTPUT.exists():
        raise FileExistsError(f'refusing to overwrite saved one-attempt observation: {OUTPUT}')
    report = {
        'scope': 'P2-A pinned original T02x top semantic VHDL port/type observation',
        'status': 'unavailable', 'entity': ENTITY, 'rv_bench_revision': RV_REVISION,
        'source_revision': SOURCE_REVISION, 'pin_status': 'unavailable',
        'comparison': {'status': 'unavailable'},
        'generic_comparison': {'status': 'unavailable'},
        'generic_selection': {'state': 'omitted', 'selected_generic_map': None,
                              'interpretation': 'original entity defaults apply; no original-top generic override was selected',
                              'saved_wrapper_generic_map': {'PIPELINED_WISHBONE': True},
                              'saved_wrapper_generic_map_scope': 'generated wrapper/harness, not original top'},
        'role_groups': ROLE_GROUPS,
        'role_provenance': 'accepted T02x source report and original entity names; XML has no role semantics',
        'source_report_comparison': {'status': 'unavailable'},
        'limits': [
            'Physical backing and classic Wishbone timing remain unknown.',
            'Internal record expressions and behavior are outside this original-top port observation.',
            'No behavior, simulation, CFG-02 equality, or M2 closure is established.',
            'Only directly named integer generic defaults and explicit scalar/vector XML ranges are resolved.'
        ]}
    try:
        fixed, sources = check_pins()
        report.update(pin_status='verified', fixed_inputs=fixed, sources=sources)
        report['overlay_selection'] = 'source contrast only; saved T02x wrapper was generated'
        argv = ['ghdl', 'file-to-xml', '--std=08', '--work=work',
                *[row['path'] for row in sources]]
        report['tool_argv'] = argv
        version = subprocess.run(['ghdl', '--version'], capture_output=True,
                                 text=True, timeout=10, check=True)
        report['tool_version'] = version.stdout.splitlines()[0]
        with tempfile.TemporaryDirectory(prefix='p2a-t02x-xml-') as cwd:
            report['tool_cwd'] = cwd
            run = subprocess.run(argv, cwd=cwd, capture_output=True,
                                 text=True, timeout=60)
        report['tool_exit_code'] = run.returncode
        report['tool_diagnostic'] = run.stderr
        if run.returncode:
            raise ValueError(f'GHDL file-to-xml exited {run.returncode}')
        generics, ports = observe(run.stdout, Path(sources[2]['path']))
        report['generics'] = generics
        report['ports'] = ports
        report['port_count'] = len(ports)
        report['accepted_port_count'] = len(EXPECTED)
        report['comparison'] = compare_ports(ports, EXPECTED)
        report['generic_comparison'] = compare_generics(generics)
        report['source_report_comparison'] = {
            'status': report['comparison']['status'],
            'critical_claims': {
                'clock_reset': 'clk_i input clock and rst_ni input active-low reset are source-role annotations',
                'instruction_data': 'distinct instruction and data request/grant/response-valid/address/read-data ports',
                'data_write': 'data_we_o, data_be_o, and data_wdata_o outputs',
                'physical_memories': 'unknown',
                'record_expressions': 'unsupported; no original-top record port is claimed resolved',
            },
            'basis': 'ordered XML modes/types/widths against original source declarations and accepted report'
        }
        if report['generic_comparison']['status'] != 'matched':
            report['limits'].append('One or more generic defaults remain unresolved or differ; see generic_comparison.')
        if any(p['type'].get('limit') for p in ports):
            report['limits'].append('Some port type/range expressions remain unresolved; see per-port limit.')
        statuses = [report['comparison']['status'], report['generic_comparison']['status']]
        report['status'] = ('mismatch' if 'mismatch' in statuses else
                            'partial/unresolved' if 'partial/unresolved' in statuses else 'matched')
    except (OSError, ValueError, KeyError, ET.ParseError, subprocess.CalledProcessError,
            subprocess.TimeoutExpired) as exc:
        report['reason'] = str(exc)
    with OUTPUT.open('x') as saved:
        saved.write(json.dumps(report, indent=2) + '\n')
    print(f"{report['status']}: {OUTPUT}")


if __name__ == '__main__':
    main()

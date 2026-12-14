"""Fixture-specific final GPR decision for the second P1-C broken wrapper."""
from __future__ import annotations


EXPECTED = {
    14: ('1123e1ad', '0023e1ad'),
    15: ('db25ed37', '0025ed37'),
}
CASE2_SHA256 = 'a311146f9a11123c66c1be7b90dfd38fc028ec3bbf834c327ab42dc6ed01902d'
SMOKE_IMAGE_SHA256 = '5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec'


def _require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def _last_rvfi_write(report: dict, register: int) -> dict:
    rows = [row for row in report['rvfi']['retired'] if row['rd'] == register]
    _require(bool(rows), f'missing last RVFI write x{register}')
    row = rows[-1]
    _require(row['trap'] == 0 and len(row['value']) == 8, f'corrupt RVFI write x{register}')
    int(row['value'], 16)
    return row


def _terminal_low32(report: dict, register: int) -> str:
    value = report['rvfi']['terminal_bound_snapshot']['gpr'][str(register)]
    _require(isinstance(value, str) and len(value) >= 8, f'missing terminal x{register}')
    int(value, 16)
    return value[-8:].lower()


def qualify_case2_terminal_gpr(reference: dict, case2: dict, smoke: dict) -> dict:
    """Require pinned completed state, then return the two architectural differences."""
    _require(reference['status'] == case2['status'] == 'measured', 'incomplete ACT run')
    _require(reference['validator']['status'] == case2['validator']['status'] == 'pass',
             'ACT validator did not complete')
    _require(reference['reference_wrapper_sha256'] == case2['reference_wrapper_sha256'],
             'unmatched repaired C')
    _require(case2['mutant_wrapper_sha256'] == CASE2_SHA256, 'mutant source changed')
    _require(reference['image_sha256'] == case2['image_sha256'] and
             reference['top_sha256'] == case2['top_sha256'] and
             reference['cpp_sha256'] == case2['cpp_sha256'], 'unmatched ACT image or stop window')
    _require(smoke['status'] == 'pass' and smoke['validator']['status'] == 'pass' and
             smoke['mutant_wrapper_sha256'] == CASE2_SHA256 and
             smoke['smoke_image_sha256'] == SMOKE_IMAGE_SHA256,
             'exact-mutant historical signature did not pass')
    for name, report in (('C', reference), ('case2', case2)):
        edge = report['edge_monitor']
        totals = edge['totals']
        _require(edge['first_unmatched'] is None and edge['terminal_cutoff_accounted'] and
                 edge['outstanding'] == {'I': 1, 'D': 0}, f'{name}: invalid terminal edge cutoff')
        _require(totals == {'instr_accept': 3818, 'instr_response': 3817,
                            'data_accept': 879, 'data_response': 879},
                 f'{name}: DATA or instruction response not paired')
        _require(report['rvfi']['terminal_bound_snapshot']['tohost_word'] == '00000001',
                 f'{name}: wrong terminal tohost')
        writes = report['retired_tohost_writes']
        _require(bool(writes) and writes[-1]['address'] == '00020020' and
                 writes[-1]['mask'] == 'f' and writes[-1]['value'] == '00000001',
                 f'{name}: missing completed tohost store')
    _require(case2['completed_wrong_final'] is False,
             'legacy tohost-only flag changed meaning')
    differences = {}
    for register, (expected_c, expected_case) in EXPECTED.items():
        c_write = _last_rvfi_write(reference, register)
        m_write = _last_rvfi_write(case2, register)
        _require((c_write['order'], c_write['pc'], c_write['insn']) ==
                 (m_write['order'], m_write['pc'], m_write['insn']),
                 f'x{register}: unmatched retired instruction')
        c_final = _terminal_low32(reference, register)
        m_final = _terminal_low32(case2, register)
        _require(c_write['value'].lower() == c_final == expected_c and
                 m_write['value'].lower() == m_final == expected_case and c_final != m_final,
                 f'x{register}: missing or corrupt architectural difference')
        _require(c_write['order'] < reference['retired_tohost_writes'][-1]['order'] and
                 m_write['order'] < case2['retired_tohost_writes'][-1]['order'],
                 f'x{register}: register write outside completed bound')
        differences[f'x{register}'] = {'rvfi_order': c_write['order'],
                                      'reference_low32': c_final,
                                      'case2_low32': m_final}
    return {'qualified_final_gpr_difference': True, 'scope': 'pinned ACT I-addi-00 only',
            'mutant_wrapper_sha256': CASE2_SHA256, 'terminal_tohost': '00000001',
            'differences': differences}

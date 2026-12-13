"""Compare pinned private ACT seeded wait receipts without treating timing as state."""


PINS = ('manifest_sha256', 'package_sha256', 'image_sha256',
        'private_cpp_sha256', 'private_wrapper_sha256',
        'sail_signature_sha256', 'tohost_address')


def wait_lines(raw: str) -> list[str]:
    return [line for line in raw.splitlines() if line.startswith('WAIT_SAMPLE:')]


def data_without_tick(report: dict) -> list[dict]:
    return [{key: value for key, value in edge.items() if key != 'tick'}
            for edge in report['response_edges']['data']]


def compare_seeded(first: dict, second: dict, first_raw: str, second_raw: str,
                   *, same_seed: bool) -> dict:
    for key in PINS:
        if first[key] != second[key]:
            raise ValueError(f'ACT source/input pin differs: {key}')
    expected = ('seeded', 'seeded' if same_seed else 'seeded_alt')
    if (first['wait_profile'], second['wait_profile']) != expected:
        raise ValueError('unexpected ACT seed profile pair')
    for report in (first, second):
        if (report['status'] != 'captured_completion' or
                report['validator_status'] != 'pass' or
                report['terminal_drain'] != {
                    'retired_marker_count': 1, 'timeout_marker_count': 0} or
                report['retired_write_comparison']['first_mismatch'] is not None or
                report['wait_schedule']['first_mismatch'] is not None or
                report['memory_replay']['first_invalid'] is not None or
                report['memory_replay']['first_final_mismatch'] is not None or
                any(report['reference_image_comparison'][key] is not None for key in
                    ('first_invalid', 'first_response_mismatch',
                     'first_signature_mismatch'))):
            raise ValueError('ACT receipt does not pass independent oracles')
    fields = ('retired', 'retired_mem_writes', 'final_written_words',
              'terminal_bound_snapshot')
    results = {field: first[field] == second[field] for field in fields}
    results['data_bus_without_tick'] = (
        data_without_tick(first) == data_without_tick(second))
    results['printer_bytes'] = (first['memory_replay']['printer_bytes'] ==
                                second['memory_replay']['printer_bytes'])
    results['seeded_wait_lines_equal'] = wait_lines(first_raw) == wait_lines(second_raw)
    if same_seed:
        results['all_bus_edges_equal'] = first['response_edges'] == second['response_edges']
        results['same_top'] = first['private_top_sha256'] == second['private_top_sha256']
        passed = all(results.values())
    else:
        results['different_top'] = first['private_top_sha256'] != second['private_top_sha256']
        passed = (all(value for key, value in results.items()
                      if key != 'seeded_wait_lines_equal') and
                  not results['seeded_wait_lines_equal'])
    return {'same_seed': same_seed, 'passed': passed, 'comparisons': results,
            'core_edges': [len(report['response_edges']['core'])
                           for report in (first, second)],
            'data_edges': [len(report['response_edges']['data'])
                           for report in (first, second)]}

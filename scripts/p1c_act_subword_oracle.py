"""Source-bound RVFI load result check against accepted 32-bit DATA responses."""


LOAD_WIDTH = {0: (1, True), 1: (2, True), 2: (4, True),
              4: (1, False), 5: (2, False)}


def parse_retload(raw: str) -> list[dict]:
    rows = []
    for line in raw.splitlines():
        if line.startswith('RETLOAD:'):
            order, slot, address, mask, data = line[8:].split(',')
            rows.append({'order': int(order), 'slot': int(slot),
                         'address': int(address, 16), 'mask': int(mask, 16),
                         'data': int(data, 16)})
    return rows


def compare_subword_loads(retired: list[dict], rows: list[dict],
                          data_edges: list[dict]) -> dict:
    loads = [entry for entry in retired if not entry['trap'] and
             int(entry['insn'], 16) & 0x7f == 0x03]
    reads = [edge for edge in data_edges if not edge['write']]
    counts = {'lb': 0, 'lbu': 0, 'lh': 0, 'lhu': 0, 'lw': 0}
    names = {0: 'lb', 1: 'lh', 2: 'lw', 4: 'lbu', 5: 'lhu'}
    if len(loads) != len(rows) or len(loads) != len(reads):
        return {'loads': len(loads), 'read_edges': len(reads),
                'rvfi_load_rows': len(rows), 'counts': counts,
                'first_mismatch': {'kind': 'load_response_count'}}
    for index, (entry, row, edge) in enumerate(zip(loads, rows, reads)):
        insn = int(entry['insn'], 16)
        kind = (insn >> 12) & 7
        if kind not in LOAD_WIDTH:
            return {'loads': len(loads), 'read_edges': len(reads),
                    'rvfi_load_rows': len(rows), 'counts': counts,
                    'first_mismatch': {'index': index, 'kind': 'unsupported_load_width'}}
        size, signed = LOAD_WIDTH[kind]
        counts[names[kind]] += 1
        address = row['address']
        offset = address & 3
        if offset + size > 4:
            reason = 'split_load_not_qualified'
        elif (row['order'] != entry['order'] or row['slot'] != 0 or
              row['mask'] != ((1 << size) - 1) << offset or
              edge['address'] != (address & ~3) or
              edge['mask'] != row['mask']):
            reason = 'load_address_or_mask'
        else:
            value = (edge['rdata'] >> (8 * offset)) & ((1 << (8 * size)) - 1)
            if signed and value & (1 << (8 * size - 1)):
                value |= (0xffffffff << (8 * size)) & 0xffffffff
            expected = 0 if entry['rd'] == 0 else value
            reason = None if int(entry['value'], 16) == expected else 'load_result'
        if reason:
            return {'loads': len(loads), 'read_edges': len(reads),
                    'rvfi_load_rows': len(rows), 'counts': counts,
                    'first_mismatch': {'index': index, 'kind': reason,
                                       'order': entry['order'], 'row': row,
                                       'edge': edge, 'retired': entry}}
    return {'loads': len(loads), 'read_edges': len(reads),
            'rvfi_load_rows': len(rows), 'counts': counts, 'first_mismatch': None}

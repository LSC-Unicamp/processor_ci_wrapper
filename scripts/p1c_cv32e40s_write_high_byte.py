"""Private ACT candidate: drop the upper write-data byte, preserving strobes."""
from __future__ import annotations

import sys
import p1c_cv32e40s_read_lane_diagnostic as diagnostic

RAW_PORT = b'.data_wdata_o        (data_mem_data_out),'
DATA_DECL = b'logic [31:0] data_rdata_q;'


def mutate(original: bytes) -> bytes:
    assert original.count(RAW_PORT) == 1 and original.count(DATA_DECL) == 1
    source = original.replace(DATA_DECL, DATA_DECL + b'''
logic [31:0] data_mem_data_raw;
assign data_mem_data_out = {8'b0, data_mem_data_raw[23:0]};''')
    return source.replace(RAW_PORT, b'.data_wdata_o        (data_mem_data_raw),')


diagnostic.MUTATE = mutate
diagnostic.MUTATION_DESCRIPTION = {
    'profile': 'upper_write_data_byte_forced_zero',
    'raw_port': RAW_PORT.decode(),
    'effect': 'only bits 31:24 of wrapper data-memory write output are forced zero; byte selects unchanged',
}

if __name__ == '__main__':
    if '--smoke' in sys.argv:
        sys.argv.remove('--smoke')
        import p1c_cv32e40s_high_region_smoke as smoke
        raise SystemExit(smoke.main())
    raise SystemExit(diagnostic.main())

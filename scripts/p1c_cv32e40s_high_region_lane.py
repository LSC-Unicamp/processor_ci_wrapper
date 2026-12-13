"""Private ACT candidate: return swapped halfwords for data reads in bit-16 region."""
from __future__ import annotations

import p1c_cv32e40s_read_lane_diagnostic as diagnostic

diagnostic.NEW = (
    b'data_rdata_q <= data_mem_addr[16] ? '
    b'{_data_mem_data_in[15:0], _data_mem_data_in[31:16]} : '
    b'_data_mem_data_in;'
)

if __name__ == '__main__':
    raise SystemExit(diagnostic.main())

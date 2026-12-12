# VHDL AHB SINGLE no-ACK hold

The selected VHDL `HOLD_SINGLE_REQUEST=true` path previously passed a two-sample delayed-ACK read/write check (`2387b99`). This bounded follow-up keeps the independent slave's ACK low for both read and write. The selected adapter source `internal/ahblite_to_wishbone.vhd` is pinned before and after the run at SHA-256 `354213014882a0ccd4e062ef35e980a6db62b6e257eb10176914b2f04f90bebb`.

`python3 -m pytest -q tests/test_p4a_ahb_vhdl_stalled_single.py` passed with one GHDL VHDL-2008 analysis, one elaboration and six short runs: four prior default/enabled read/write controls plus the two new no-ACK cases. In each no-ACK case the independent slave sampled the same selected address, direction, full-word select and write data where applicable on six consecutive falling edges. CYC/STB stayed high; ACK count and completion remained zero, and `HREADYOUT` stayed low. No production source changed in this increment.

This covers six finite slave samples only. Reset during the wait, changed live write data, other transfer sizes, burst timing, production option selection, CFG-02 and P4-A closure remain open.

# VHDL AHB valid-transfer option

The original VHDL adapter starts a request when `(HTRANS(1) or HWRITE) and HREADY`, so `HTRANS=IDLE` with `HWRITE=1` can launch a WB write. This change adds default-off `REQUIRE_VALID_HTRANS : boolean := false` to `internal/ahblite_to_wishbone.vhd`. When selected, its start predicate requires `HTRANS(1)` and `HREADY`; the historical default predicate is retained. The option is independent of `HOLD_SINGLE_REQUEST` and does not change burst processing.

Source SHA-256 before the change was `43bbd04ea8c7b425712cfddd7c3b207805d5e2bc708bc30472d3aaebc0e3b09f`; the edited SHA-256 is `354213014882a0ccd4e062ef35e980a6db62b6e257eb10176914b2f04f90bebb`. `python3 -m pytest -q tests/test_p4a_ahb_vhdl_transfer_validity.py tests/test_p4a_ahb_vhdl_stalled_single.py` passed both focused tests. The new independent-slave fixture used one GHDL analysis/elaboration and three short runs; rerunning the prior held-request fixture used a second analysis/elaboration and four short runs. No attempt failed in this increment. `py_compile` and whitespace checks passed.

| Selection and offered transfer | Bounded observation |
| --- | --- |
| Default, IDLE with `HWRITE=1` | One WB write reaches the independent slave and completes on one ACK, reproducing the invalid-transfer behavior. |
| `REQUIRE_VALID_HTRANS=true`, same IDLE input | No WB request or ACK through the bounded window. |
| `REQUIRE_VALID_HTRANS=true`, NONSEQ write | One checked WB request at `0x1040` with data `0xA1B2C3D4` and full-word select completes on one independent ACK. |

The prior default/selected SINGLE hold tests still pass on the edited source. This check covers one IDLE write and one NONSEQ write; SEQ/BUSY, read validity, broader stalls, reset, burst semantics, production option selection, CFG-02 and P4-A closure remain open.

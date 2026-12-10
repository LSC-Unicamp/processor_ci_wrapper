# P4-A bounded AHB SINGLE held-request opt-in — 2026-12-10

## Source identity and scope

The accepted old-source observation at `c2a91a0` / `f3e777e` is retained in [the static evidence note](p4a-ahb-single-handshake-2026-12-10.md). Its adapter SHA-256 is `1ed625a66972a185f62b0150b4fbcce1cab4a44918f085580683e59a965e039d`; that note's statement about a focused-test pin describes the historical probe. The corrected adapter SHA-256 is `610ddf680b005194dfaf9da12ee95e456ae2ed94695eeaffef2524164581bcb1`. The current focused probe has no current-file SHA assertion: it exercises the parameter default dynamically.

`HOLD_SINGLE_REQUEST` is an explicit adapter parameter, defaulting to `0`. When set to `1`, the existing active, nonburst request keeps `wb_cyc` and `wb_stb` asserted on unacknowledged edges. The accepted address, write direction and strobe remain in the existing registers. The ACK path still clears the request and produces the existing response. No other adapter change was needed for these exact transfers. Default behavior follows the old clocked deassertion; burst handling is outside this correction.

## Independent edge check

One Verilator build includes a default-parameter instance and an opt-in instance receiving identical inputs. Each of two short runs sends one aligned 32-bit NONSEQ SINGLE read or write, waits for two edges with no ACK, supplies ACK and read data on edge 4, then samples edge 5. The test checks request and accepted control at each wait edge, write data stability, `HREADYOUT`, `HRDATA`, `HRESP`, and the internal completion pulse. The scripted ACK lets the legacy instance complete diagnostically even though its request was withdrawn; only the opt-in instance presents a valid held request to that responder.

| Transfer | Default instance, edges 2–3 | Opt-in instance, edges 2–3 | ACK edge 4 |
| --- | --- | --- | --- |
| Read, address `0x1040` | `wb_cyc/stb=0/0`; held-request violation | `wb_cyc/stb=1/1`, address/control stable | Request clears, one completion, `HRDATA=0xa5c31d72` |
| Write, address `0x1084` | `wb_cyc/stb=0/0`; held-request violation | `wb_cyc/stb=1/1`, address/control and `wb_dat_w=0x63b4e219` stable | Request clears, one completion, `HRDATA=0xa5c31d72` |

The completion pulse is zero before ACK, one on edge 4, and zero on edge 5. `HREADYOUT` is low while waiting and high after completion. This proves only the bounded delayed-ACK SINGLE read and write behavior observed here. P4-A, CFG-02 parity, and broader protocol qualification remain open; this does not claim burst or full AHB support.

## Verification

`python -m py_compile tests/test_p4a_ahb_single_handshake.py` passed. `python -m pytest -q -s tests/test_p4a_ahb_single_handshake.py` passed (one Verilator compile, two six-edge runs). `git diff --check` passed. Changes are left uncommitted for serial supervisor review.

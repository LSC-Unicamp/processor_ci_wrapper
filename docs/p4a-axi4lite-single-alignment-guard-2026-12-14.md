# Named AXI4-Lite Single runtime alignment guard — 2026-12-14

Base for the correction: Wrapper `3c00adf`; the implementation and
current P2 repeat were rebased onto foundation `d7409c5`. This closes
the concrete [P4-A clause-3 leak](p4a-eight-route-current-tip-gate-review-2026-12-14.md)
for the exact SV/VHDL `lite32-serial-okay-cancel-v1` Single selection.
The declared route types, capability ID and frozen checklist are unchanged.

## Selected behavior and compatibility

The SV and VHDL adapters have a new default-off
`SINGLE_ALIGNED_ADDR_GUARD` parameter/generic. Only the exact named
Single public route forwards `1`/`true`; unprofiled true, Dual true,
omitted/false and legacy paths do not forward it. An accepted write
with AWADDR low bits nonzero still collects its AW and W phases, then
emits one held SLVERR B response without launching WB. An accepted
unaligned AR emits a held SLVERR R response with zero data and no WB.
Consuming either response returns the selected FSM to request-ready;
reset clears its state. Aligned requests use the existing WB and OKAY
paths. Both selected generated adapter receipts require the new exact
parameter while retaining their existing port-edge checks.

The independent generated-wrapper programs in each language offer an
invalid write at `0x1041`, an invalid read at `0x1042`, then an aligned
write and same-address read at `0x1040`. Each invalid response must
remain asserted through three held observations and launch no WB
request. The sink accepts only the two aligned WB requests, holds each
for two samples before one ACK, changes only byte lane 0 of its one
stored word from `0x11223344` to `0x112233D4` on the write ACK, and
returns that stored word to the later read. The core checks both
SLVERR responses, both OKAY responses and the stored readback; the
sink checks address, mask, data, held WB fields, exact request/ACK
counts and terminal memory state. This is one bounded arrival and
recovery schedule, not a complete AXI4-Lite acceptance matrix.

| Pin | Before | Current |
| --- | --- | --- |
| SV adapter | `0299553c5a0c6541094b4519e1a7b06b793638bf9e5af0c03500a74080a07238` | `f239f2b687ba6e43b3d58a0581521e62a6bef857c34bd8d9ba0ebd6fcc837cca` |
| VHDL adapter | `e78076a481522858fe9cb8524c9b986d5eb802754333dee0cf6c713512e99c69` | `ca5e2a21208703d514f8ac23d8475e7b977d6aa03dd6ea9fe4605c9a1db3a3e9` |
| SV P2 selected candidate | `7b8afa4492c5d8009864ef557e079b3a78b57baa1e3f1133e621fa4b6c0fec7c` | `c459118c48047c088f15505f98c86791454350e8844704e0fc43d94207447caf` |
| VHDL P2 selected candidate | `68490bd1f3ad7b4a547b5799a88a18ddd5b354d3b444a165359cf409f611d193` | `c903f84e7825339a064591dbb92e410e229ba1a4885b573955903d11e4eeb908` |

The P2 selected source/bench pins remain SV
`206dc46b91fe3f517ad907518cace3755649b10fb52be9618bd811f05b6d531c` /
`824312242f7f1b7686d1a7f4c45567b0eb3211ed7e3715e25ce54cf20b010295`
and VHDL
`fd886d65ea200816b18ac14ca2e2ea149cc12685351cda81e46cfb10bf51b62e` /
`8bdb724889e86396c26160cb7150b7552957cd36e674d7191ac7851c2ac04cb1`.
The new feature core/bench SHA-256 pairs are SV
`3882160c882f361a5e38797a7ddf01edb8f3e90d0e24c6b8027c73b2bade69d2` /
`b32f21a377961b829262031dbe10f7aa973a92f5cb7b1c78d07f387200d7a8fe`
and VHDL
`ca9d97a264fcd01459f4cdb149fe32e2b2261cac26c9740c3d27298af1d98d5d` /
`497919006c8ec815b8b967878df475449451c9d22556387a1407151cff12fb5e`.
The VHDL feature wrapper has its own source-specific SHA-256
`bf0a1140f237cccc2c21e24e116bfa776be66cbebd0fbd753e5d7ea668911e37`;
its P2 fixture candidate retains the distinct current hash above.

## Focused execution and first mismatch

All HDL jobs used isolated `/tmp/p4a-axi4lite-align-*` roots,
`MAKEFLAGS=-j1`, a Verilator `-j 1` compile where applicable, and
bounded outer timeouts. Preflight before the first feature invocation
measured 15,261,152 KiB `MemAvailable` and 5,364,088,832 bytes free
under `/tmp`; before the VHDL-only retry, 14,573,096 KiB and
5,362,716,672 bytes; before the rebased P2 repeat, 15,206,496 KiB
and 5,362,581,504 bytes. Each exceeded 12 GiB/4 GiB.

| Focused command | Outcome |
| --- | --- |
| `python -m pytest -q -s tests/test_p4a_axi4lite_named_single_alignment_guard.py --basetemp=/tmp/p4a-axi4lite-align-feature/pytest` | SV Verilator compile/run passed and emitted `AXI4LITE_SV_ALIGN_GUARD_PASS rejected=2 requests=2 acks=2 store=112233d4` at 957 ns. The VHDL case failed **before HDL** because the test incorrectly expected the P2 fixture's wrapper hash for its different feature source; paired invocation 1 passed, 1 failed in 5.29 s. |
| `python -m pytest -q -s 'tests/test_p4a_axi4lite_named_single_alignment_guard.py::test_public_named_single_alignment_guard[True]' --basetemp=/tmp/p4a-axi4lite-align-feature/vhdl-retry` | After pinning the distinct VHDL feature hash, GHDL analysis/elaboration/run all returned zero; core completion and `AXI4LITE_VHDL_ALIGN_GUARD_PASS rejected=2 requests=2 acks=2 store=112233d4` appeared once at 450 ns. 1 passed in 0.16 s. |
| `python -m pytest -q -s tests/test_p2c_axi4lite_single_public_promotion.py --basetemp=/tmp/p4a-axi4lite-align-p2c/pytest` | On the initial base plus guard: 2 passed in 11.00 s, with two real promotions and source-drift preservation per language. |
| Same P2-C command with `--basetemp=/tmp/p4a-axi4lite-align-p2c-final/pytest` | After rebasing onto `d7409c5`: 2 passed in 10.97 s; outer 11.26 s, 400,064 KiB peak RSS. Both promoted SV candidates had the current SV hash; both VHDL candidates had the current VHDL hash. Source-drift failure again preserved known-good output. |

The feature renderer mocks source preprocessing and selected-top
observation while using the real public generator and strict rendered
binding; the real P2-C repeat exercises observation, preprocessing,
binding, staged HDL validation and promotion without those mocks.
Focused pure profile, strict binding and drift controls passed 34/34;
four omitted/false compatibility controls passed; two rebased P4-B
AXI4-Lite Single current-pin controls passed. Python syntax and
`git diff --check` passed. No broad suite ran.

The previously pinned unprofiled SV Single wrapper remained byte-identical
at SHA-256 `b8ab7219ae3d9253dd134050d2f1580bf66da311ad2c9112f8dbeb5f42b16518`.
SV and VHDL unprofiled Dual true wrappers matched the pre-change
foundation hashes exactly:
`bf961c3a905fe954fe1f86cf7537473d5981dd0d90849e29cc9fa9599daba6ba`
and `ca88a7f68972c59bed8f8461b345f63c61cecbbafc719719a1e21c66fe4843e7`.
Omitted/false baseline tests retained their saved hashes and passed.

Only current staged validator, strict candidate test and production
SV Dual validator source hashes were refreshed. The older P0-C/P1/P4
test receipts that pin prior adapter source bytes remain historical;
they cannot be presented as current-source executable results without
their own requalification. The [P2 audit addendum](p2-eight-route-current-pin-audit-2026-12-14.md)
records the two current route certificates. This correction handles
the live alignment exclusion for named AXI4-Lite Single only; other
P4-A channel, stall, reset and error scope remains open.

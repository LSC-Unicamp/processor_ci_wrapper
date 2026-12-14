# AXI4-Lite Single selected backed readback — 2026-12-14

Starting from Wrapper `9760eca`, this replaces the fixed SV and VHDL
AXI4-Lite Single selected fixture programs and independent benches while
retaining the same public route types and exact
`lite32-serial-okay-cancel-v1` capability. The selected source now writes
and reads the same byte address, `0x1040`. The independent delayed Wishbone
sink has one 256-word, 32-bit backing array covering byte addresses
`[0x1000, 0x1400)`. It seeds word 16 to `0x11223344`, applies selected byte
lanes once at the write ACK, returns that stored word on the later read,
and rejects an out-of-range or unaligned request. SV writes `0xA1B2C3D4`
with select `1`, requiring `0x112233D4`; VHDL writes `0x12345678` with
select `C`, requiring `0x12343344`. Both benches check the stored word and
the Processor's read response independently. They retain accepted-channel,
delayed-ACK, held-response, duplicate and initial-reset quiescence checks.

| Pin | SV SHA-256 | VHDL SHA-256 |
| --- | --- | --- |
| Selected core source | `206dc46b91fe3f517ad907518cace3755649b10fb52be9618bd811f05b6d531c` | `fd886d65ea200816b18ac14ca2e2ea149cc12685351cda81e46cfb10bf51b62e` |
| Independent memory bench | `824312242f7f1b7686d1a7f4c45567b0eb3211ed7e3715e25ce54cf20b010295` | `8bdb724889e86396c26160cb7150b7552957cd36e674d7191ac7851c2ac04cb1` |
| Selected generated candidate | `7b8afa4492c5d8009864ef557e079b3a78b57baa1e3f1133e621fa4b6c0fec7c` | `68490bd1f3ad7b4a547b5799a88a18ddd5b354d3b444a165359cf409f611d193` |
| Adapter | `0299553c5a0c6541094b4519e1a7b06b793638bf9e5af0c03500a74080a07238` | `e78076a481522858fe9cb8524c9b986d5eb802754333dee0cf6c713512e99c69` |

The generated candidate hashes are unchanged because the wrapper still
connects the same observed ports. The selected **source** hashes changed,
so the prior source-pinned P2-C qualification was not transferred. The
focused public repeat used real selected source observation, preprocessing,
strict P2-B binding, production staged HDL validation and atomic promotion
without observer, renderer or validator mocks. Per language, the default
first job and P4-B opt-in second job promoted byte-identical candidates;
a one-byte source mutation then rejected before replacing the first
known-good candidate. This requalifies the exact changed selected sources
for P2-A/B and the two-promotion P2-C route certificate.

```text
MAKEFLAGS=-j1 timeout 180 python3 -m pytest -q tests/test_p2c_axi4lite_single_public_promotion.py --basetemp=/tmp/wrapper-p4b-axi4lite-requal-20261214
2 passed in 10.96s
```

The first two-language run used VHDL bench SHA-256
`cb919053385515828974beee8751cfb0731ae75398c0c6dd6dc0948175d47832`.
Review found that bench hardcoded word 16 while reporting a 1 KiB base-
`0x1000` store. The corrected VHDL bench now checks the address range and
four-byte alignment, computes `(byte_address - 0x1000) / 4`, and uses that
index for both write and read. Its current pin is the VHDL bench hash in
the table. Only the directly affected VHDL public repeat was rerun:

```text
MAKEFLAGS=-j1 timeout 180 python3 -m pytest -q 'tests/test_p2c_axi4lite_single_public_promotion.py::test_axi4lite_single_public_staged_repeat[True]' --basetemp=/tmp/wrapper-p4b-axi4lite-vhdl-decode-20261214
1 passed in 0.68s
```

Both VHDL promoted outputs at the corrected pin have SHA-256
`68490bd1f3ad7b4a547b5799a88a18ddd5b354d3b444a165359cf409f611d193`.
Preflight before the first run had 15,389,512 KiB `MemAvailable` and
5,591,904,256 bytes free under `/tmp`; before the correction retry it had
15,349,444 KiB and 5,589,975,040 bytes. The staged validators also enforce
the 12 GiB/4 GiB thresholds and pin the relevant Verilator/GHDL tool bytes.
Eleven focused P4-B pure admission tests and two prebuild drift controls
passed; Python syntax and diff checks passed. No broad suite ran.

## Machine receipt and remaining boundary

The existing versioned P4-B generation profile for either exact AXI4-Lite
Single route now requires the staged validator's exact
`selected-single-memory-backing/v1` result before promotion. It records a
verified **validation-harness** `single_shared` backing, 32-bit identity
width, byte-addressed base `0x1000`, selected four-byte-aligned word access,
four byte-select lanes, and a falling-edge harness memory update. The
selected core's reset is active low; the bench observes quiescence during
initial reset. CPU physical backing, system endianness, memory reset,
clock enable and general startup sequence remain `unknown`. The default
public path retains its candidate bytes and return behavior. The exact
bench/source/candidate pins and actual checked pass marker are necessary
for the receipt; a fabricated or missing backing verdict rejects the
opt-in P4-B profile before promotion.

This closes a specific selected shared-backing and masked same-address
transaction gap for two of the eight P4 routes. P4-B as a gate remains
**Open**: no selected physically split backing with independent common-
address traffic has been verified; the other Single adapter routes do not
inherit this memory arrangement; arbitrary width conversion, system endian,
reset cancellation, clock-enable and startup policies are unqualified.
The frozen P4-B clauses and checklist are unchanged. The old AXI4-Lite
source/candidate records remain historical evidence for their old fixture
identity.

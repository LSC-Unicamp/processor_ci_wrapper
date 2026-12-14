# P4-B eight-route generation receipt checkpoint — 2026-12-14

Starting from clean Wrapper `72098688356400470ae56544423d6acce2793b89`,
three source-only increments (`41fe13a`, `d8ebe90`, `db9217d`) add a
default-off `p4b_profile` API option and `--p4b-profile` CLI option. The
selected generation call returns or prints a versioned
`p4b-generation-machine-profile/v1` receipt only after its staged candidate
has passed the existing selected validator and promotion. It binds source,
authored config and candidate SHA-256; Pico and Vex also bind checked plan
SHA-256. Omitted options keep the previous wrapper bytes, validator call
shape and return behavior. No neutral `EffectiveJob` is claimed: the eight
public routes do not consume it.

## Exact selected receipts

| Route | Opt-in ID | Bound evidence | Backing result |
| --- | --- | --- | --- |
| PicoRV32 SV Wishbone Single | `pico32-single-harness-v1` | Pinned `picorv32_wb` source, authored config, checked direct plan and candidate hashes; staged validator must return its exact explicit 32-bit `single_shared` validation-harness receipt. | One verified **validation harness** store; CPU physical storage `unknown`. Generic staged verdict remains signature smoke. |
| VexRiscv SV Wishbone Dual SIMULATION | `vex32-dual-independent-sinks-v1` | Pinned source/config, 27-port plan and candidate hashes; exact response-aware staged validator must pass. The plan checks both word30-to-byte32 endpoint operations and four-bit selects. | Independent fixture sinks; memory backing and CPU physical storage `unknown`. Two endpoints/sinks do not prove two RAMs. |
| AHB-Lite Single SV/VHDL | `ahb32-single-sv-v1`, `ahb32-single-vhdl-v1` | Exact one-source and generated-candidate pins plus existing family staged verdict. | `unknown`; the finite protocol sink has no admitted physical memory arrangement. |
| AXI4-Lite Single SV/VHDL | `axi4lite32-single-sv-v1`, `axi4lite32-single-vhdl-v1` | Exact one-source and generated-candidate pins plus existing family staged verdict. | `unknown`, for the same reason. |
| Simple one-beat AXI4 Single SV/VHDL | `simple-axi4-32-single-sv-v1`, `simple-axi4-32-single-vhdl-v1` | Exact one-source and generated-candidate pins plus existing family staged verdict. | `unknown`, for the same reason. |

Each receipt separates external roles from `verified_harness_backing` and
`cpu_physical_backing`. All eight retain `cpu_physical_backing='unknown'`.
The admitted width is 32-bit endpoint and 32-bit sink. Pico records a byte
address to the standard base-zero harness and four byte-select positions;
Vex records the exact 30-bit word address left shift to a 32-bit byte
endpoint. The six Single adapter receipts leave address unit/base,
alignment and mask behavior `unknown` where the family sink does not prove
a memory policy. System endianness and startup sequence remain `unknown` on
all eight. Pico leaves CPU reset polarity and clock enable unknown; Vex
records the plan's active-high CPU reset but leaves startup and memory reset
unknown. A profile ID naming an unsupported width or route rejects before
promotion; no 64-bit CPU conversion is admitted.

The receipt's `evidence_level` names the source/harness or source/sink
boundary. It is **not** a P4-B pass status. A source-pinned family validator
can establish an exact candidate and response trace without proving a
physical backing. A CLI opt-in emits the receipt as JSON on stdout; API
callers receive a detached dictionary. No sidecar is written next to the
promoted wrapper. Existing callable compatibility routes cannot request one
of these profiles and inherit a P4-B claim.

## Check and limits

`python3 -m pytest -q tests/test_p4b_pico_generation_profile.py` passed
**11 focused pure cases** in 0.48 s. These cover Pico candidate/source/plan
hash binding and known-good preservation on a missing harness receipt, the
default Pico call shape, Vex's actual source-only renderer with mocked
staged verdict, six family source/candidate admissions and unsupported 64-bit
profile IDs. Two existing focused Vex default/failure-preservation pure
controls passed in 0.23 s. Python compilation and `git diff --check` passed.
No new HDL build or runtime was run; the six Single public generation paths
have pure admission tests but no new end-to-end opt-in invocation. Their
previous staged HDL verdicts remain pinned to their original candidates.

| Source at `db9217d` | SHA-256 |
| --- | --- |
| `main.py` | `bb98d2ae87a7e227008e1f76a758f1c3a2532e8c141a82b99a2e75bfd8c0e56c` |
| `core/p4b_generation_profile.py` | `e0ecfaf0fd2a4431c31601d2241d098e93dc4c9df28cfa33703ca4ba3c9e2c48` |
| `core/hdl_process.py` | `93f820cbf0ef1ee69ef21352712ed0b7d6d097fe8afbfd0d23c8971962ef84a3` |
| `core/vexriscv_dual_direct_plan.py` | `fe4143ff1b2808d401d301a31ea0e5966fb276602ab290352d9e2ba2c99066fa` |

P4-B remains **Open** against its unchanged three clauses. Clause (1)
still needs a physically split backing and the right memory behavior on
the declared jobs; only Pico's validation harness has a selected shared
backing receipt. Clause (2) still needs source-grounded system endian,
base/alignment, reset/clock-enable/startup and corresponding transaction
checks for supported settings across the eight routes. Clause (3) now has
finite opt-in profile-ID/32-bit rejection, but broader incompatible
conversion and topology requests require exact admission at the public
generation boundary. The frozen checklist and ledger are unchanged.

The later [eight-route harness backing verdict](p4b-eight-route-harness-backing-verdict-2026-12-14.md)
supersedes the `unknown` harness-backing entries above for the requalified
AHB-Lite, AXI4-Lite and simple AXI4 Single fixture sources. This original
checkpoint remains the record of its earlier source/candidate pins.

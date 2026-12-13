# P1-D selected real-core load/store response comparison

The [focused opt-in test](../tests/test_p1d_real_core_load_store_pair.py)
ran the same five RV32I words on the selected CV32E40S SV C overlay and
selected NEORV32 VHDL generated-wrapper fixture. The program at PC 0 is
`addi x1,x0,0x100; lw x2,0(x1); sw x2,4(x1); sw x2,60(x0); jal x0,0`.
Each case has a private build root and instruction/data image. The supplied
word at byte address `0x100` is **5**, chosen so the final store at `0x3c`
uses the validator's existing `(0x3c,5)` signature. This replaces the
earlier proposed `0x12345678` payload; both actual images and the shared
expectation were 5 before either HDL run.

The [saved receipt](p1d-real-core-load-store-pair-2026-12-13.json) records
both attempts, source/config/wrapper and image hashes, resource preflight,
exact compiled and runtime argv, return codes, raw stdout/stderr hashes,
isolated build paths and first-mismatch decisions. CV used the accepted C
overlay bytes, core revision and flat config. Its containing RV-Bench
checkout advanced from the older ACT helper's `bc479527` to `218473a`;
the test recorded the new containing revision and separately checked the
selected bytes. NEORV32 used the accepted 20 ordered source pins, selected
47 generic actuals and 13 associations. The CV case used a coherent private
memory; the VHDL case used separate instruction and data images. Neither
changed a canonical config, core, or wrapper.

| Case | Normalized data response events | Terminal result |
| --- | --- | --- |
| CV32E40S SV | read `0x100 → 5`, write `0x104 = 5`, write `0x3c = 5` at sampled cycles 26, 30, 32 | `pass` at `runtime`, explicit completion record |
| NEORV32 VHDL | the same three events at settled rising-edge times 125, 185, 245 ns | `pass` at `signature`, with the validator's `smoke_only` limit |

The comparison ignores cycle equality and compares only ordered direction,
byte address and value through the completion write. The CV private memory
acknowledges active requests immediately; the VHDL event extractor selects
rising edges where data-memory `CYC`, `STB` and `ACK` are all high. Repeated
sampling of an unchanged held request is collapsed, so this check does not
prove duplicate-request exclusion or full final GPR state. It does prove the
selected real cores used the supplied load response to produce the same
following store and completion value for this small program.

The first attempt completed both HDL jobs but its local CV observer omitted
the validator's required `0xADDR,0xVALUE,cycle` signature line and its parser
dropped the first character after `P1D_EVENT:`. CV therefore reported
`signature_missing` and the comparison mislabeled its two writes as reads;
the raw CV stdout already contained the correct three events. Only those
two observer mistakes were corrected. The targeted retry passed one focused
pytest case in 13.99 s; all two Verilator and four GHDL stage return codes
were zero. The failed first receipt remains preserved separately in the
committed JSON. The pure oracle test passed, as did Python syntax and diff
checks. No broad suite ran. Process peak RSS was not recorded; launch
preflight met the 12 GiB available-memory and 4 GiB `/tmp` thresholds.

This is one same-program real-core bus and completion comparison, advancing
the original Phase 1 §1D supported-profile parity question. It does not
qualify strict mode on either real core, wider ISA workloads, later duplicate
transactions, final register state, or default wrapper generation. The
NEORV32 validator result remains signature smoke even though this separate
comparison checks its three response events. P1-D and M1 remain Open under
their original frozen criteria; the checklist and ledger were not edited.

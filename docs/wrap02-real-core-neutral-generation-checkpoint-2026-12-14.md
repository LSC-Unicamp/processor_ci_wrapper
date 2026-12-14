# WRAP-02 selected real-core neutral generation checkpoint

The default-off `--neutral-generation --neutral-core-config` command now
accepts three additional exact generation paths: the reviewed Ibex SV
overlay, the F03x typed VHDL overlay and the generated NEORV32 VHDL record
binding. The existing flat commands and outputs remain available. The flat
config still supplies reviewed port and bus connections; the matched neutral
`EffectiveJob` supplies ordered validation sources, frontend options,
libraries and execution policy. Source, config, frontend, overlay and include
inputs are checked before staging and promotion. A staged candidate passes
the selected real compiler and bounded runtime before replacement.

| Selected public route | Neutral source selection | Executed stages | Promoted wrapper | Comparison |
| --- | --- | --- | --- | --- |
| Ibex dual SV overlay | 58 authored base files, 65 final ordered compile files | Verilator compile and run, both 0; signature smoke | `7b2949d9…` | Final 65-file order and normalized executed argv equal the earlier selected job. The earlier overlay SHA was `795a51…`, so wrapper-byte equality is unavailable. |
| F03x typed dual VHDL overlay | 9 pinned files, `PIPELINED_WISHBONE=true`, `work` | GHDL import, elaborate and run, all 0; signature smoke | `a7c6dec6…` | Wrapper bytes and all three normalized executed argv lists equal the selected typed job. |
| NEORV32 generated dual VHDL record binding | 20 pinned files in `neorv32`, wrapper and harness in `work`; 47 selected CPU generic actuals and 13 typed connections remain flat-config checked | GHDL source import, wrapper import, elaborate and run, all 0; signature smoke | `64493e39…` | Wrapper bytes, source hashes, libraries and all four normalized executed argv lists equal the prior selected validation job. |

The retained raw receipts are [Ibex](wrap02-ibex-neutral-generated-2026-12-14.json)
(`d6600510…`), [F03x](wrap02-f03x-neutral-generated-2026-12-14.json)
(`52490706…`) and [NEORV32](wrap02-neorv32-neutral-generated-2026-12-14.json)
(`e68b87fd…`). Each receipt records its exact neutral and flat config hashes,
tool digest, ordered RTL digests, staged and promoted wrapper digests, program
inputs, command argv, return codes and validation result. The F03x and
NEORV32 typed results use selected explicit values; they do not turn the
historical frozen command capture into an executed job. Ibex's changed
overlay digest is reported as a deliberate current selected artifact drift,
even though its compile command shape agrees with the earlier job.

The focused saved-receipt, neutral generated SV, neutral validation and typed
VHDL suites passed 18 tests and 7 subtests. The NEORV32 public generation
command additionally passed its four real GHDL stages. These are command
and signature checks. They do not establish independent response behavior,
full protocol acceptance, machine settings or ISA correctness for these
three compatibility routes. The eight P2-certified public route types remain
the declared support set; [P4-A](p4a-eight-route-closure-decision-2026-12-14.md),
[P4-B](p4b-eight-route-closure-decision-2026-12-14.md) and the selected P4-C
profile are already Closed at their documented finite boundaries. This
checkpoint does not expand those certificates. Parent WRAP-02 remains Open
for its production neutral-job migration; the frozen checklist, criteria,
gate IDs and denominator are unchanged.

T02x and the NOEL-V/ReonV overlays are outside this positive migration:
their selected bounded validation jobs have unresolved runtime failures.
PicoRV32 and VexRiscv use separate P2-certified generation paths; this
change does not route those public commands through `--neutral-generation`.

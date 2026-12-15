# Phase 6 local qualification closure — 2026-12-15

## Accepted scope

The owner selected **two real-core representatives plus the existing certified
protocol fixtures**. The real jobs are the pinned PicoRV32 SV Single Wishbone
subword program and the pinned NEORV32 VHDL dual-request Custom/native five-word
program. NEORV32 is an accepted directed compatibility profile here, not a ninth
P2-certified public route. The six AHB-Lite, AXI4-Lite and simple one-beat AXI4
SV/VHDL protocol fixtures cover the other bus/language behavior. Their generated
golden-wrapper and promotion certificates remain the [eight-route P2/P4 decision](p2-current-tip-route-closure-2026-12-14.md);
this Phase 6 run does not recertify other callable routes.

Executable **local** tiers are the closure target. Hosted CI is deferred by owner
decision. No ISA-specific workload or ProcessorCI Tests suite is claimed here.
The directed five-word and subword programs already in Wrapper validation are
reused; all stimuli are deterministic, so no random seed is consumed.

## Commands and accepted run

The accepted 2026-12-15 run used these commands from its recorded checkout:

```sh
python3 -m scripts.p6_local_tiers quick --artifact-root /tmp/wrapper-p6-quick-RUN
python3 -m scripts.p6_local_tiers protocol --artifact-root /tmp/wrapper-p6-protocol-RUN
python3 -m scripts.p6_local_tiers core --artifact-root /tmp/wrapper-p6-core-RUN
python3 -m scripts.p6_local_tiers broad --artifact-root /tmp/wrapper-p6-broad-RUN
```

The current command is `python3 -m scripts.qualification_tiers <tier>
--artifact-root <fresh-dir>`. The 2026-12-15 script rename keeps the old
receipts and their command hashes historical; current runs produce new keys.

`--list` prints a tier's argv without executing it. Quick runs focused
schema/plan, neutral-input, compatibility, MCP workflow and report tests.
Protocol runs six **current-source** fixtures, one for each AHB/AXI adapter and
HDL. The new [test](../tests/test_p6_current_protocol_fixtures.py) pins each
current adapter digest and invokes its existing independent bench; the archived
test nodes and saved receipts remain pinned to their original source and skip on
drift. Core runs the [Pico](../scripts/pico_wiring_matrix.py) and
[NEORV32](../scripts/neorv32_wiring_matrix.py) matrices serially. Broad is
the on-demand full pytest tier; it is available but was not run for this
bounded closure. Historical evidence nodes are expected to skip when their
immutable source pins drift, while current-route nodes continue running.

| Tier | Result | Peak child RSS | Portable tier key | Saved receipt |
| --- | --- | ---: | --- | --- |
| quick | 54 passed, 7 subtests passed, 65.45 s | 400,096 KiB | `345be8bc167e69ccb5f292ca240c0d1220c192a6d258a08af30c28504f978ff7` | [quick.json](evidence/phase6/local_tiers/quick.json) |
| protocol | 6 passed, 15.84 s | 399,740 KiB | `161df0b32851264bc971d42c8075d58abe54b8b7e3f2539d427beaf89311bda2` | [protocol.json](evidence/phase6/local_tiers/protocol.json) |
| core | Pico and NEORV32 good/mutant matrices pass, 17.57 s total | 349,304 KiB reported by tier supervisor | `d943b6676eaa3c32a5d02ac0bf5bf101dd30719a8bdb244870c5a4ef727d5672` | [core.json](evidence/phase6/local_tiers/core.json) |

The accepted tier reports pin the same 763-file tracked source/test tree digest
`41515171a71703228d912b05ec4bf91adf5eca7e77f8056298c2118c3a588ed5`
and the exact Python, Verilator and GHDL binary hashes where applicable.
The executed versions were Python 3.13.2, Verilator 5.054 and GHDL 6.0.0.
Quick/protocol stdout is saved beside each receipt. The complete core step
receipts are [Pico](evidence/phase6/local_tiers/pico.json) and
[NEORV32](evidence/phase6/local_tiers/neorv32.json), with portable job keys
`b85de33ce945fdaecc9e200cd57b90e562e0cd100bcd0b8ccf90940dc39c2d0f`
and `ea64f94e2c317acee000300878f817610a036f7bd91a7a87bbc1b48a2b38db60`.
The existing [Pico](p6-pico-wiring-matrix-checkpoint-2026-12-15.md) and
[NEORV32](p6-neorv32-wiring-matrix-checkpoint-2026-12-15.md) checkpoints retain
raw logs, image hashes, normalized effective calls, resource data and first
mismatch attribution.

## Same-job negative comparison

Each real-core matrix uses one pinned core revision, tools, harness, images,
expected operations and normalized argv for a good wrapper and two one-bit
wiring mutants. Pico's good candidate passes the directed Wishbone oracle;
its byte-mask and returned-read-data mutants both fail with the expected first
transaction mismatch. NEORV32's good candidate passes three trusted VHDL ACK
events and final completion; its returned-data and external write-data bit
mutants have the expected first mismatch at event 1 and event 0, respectively.
Detection is **2/2 for each selected matrix**, not a general mutation score.
The NEORV32 validator returns `runtime_error` on mutant signature timeout before
parsing its trusted ACK file; the matrix performs a separately recorded ACK
comparison, so no production failure-label improvement is claimed.

## Resource, cache and promotion rules

The local runner requires 12 GiB MemAvailable and 4 GiB free in `/tmp` before
each simulator step. It sets `MAKEFLAGS=-j1`, a 4 GiB virtual-memory limit per
process, and per-process CPU and enclosing wall limits of 180 s quick, 300 s
protocol, 1,200 s core and 1,800 s broad. Timeout kills the step's process
group. A failed or timed-out step retains its report and stdout/stderr and
stops the tier. Core matrices retain their stricter source/tool and per-job
preflights. The tier key includes the selected tree, tier inputs, runner and
tool binary hashes; **a core cache hit additionally requires both real-core
job keys to match**. The runner records keys but never silently reuses a cache.

Manual and agent modes invoke these same commands and review the same
`report.json` plus raw evidence. An agent may propose a changed wrapper or
fixture; it cannot change references to make its own candidate pass, infer a
pass from signature smoke, or promote a failed run. Promotion requires an
independent review of input/tool pins, effective argv, the first mismatch and
the good/mutant oracle results. After review, copy the full receipt and
necessary raw evidence to an immutable evidence directory and reference its
hash in the checkpoint. Actual wrapper promotion still uses the validated
public candidate path from P2-C; this Phase 6 runner never replaces a wrapper.
Source, tool, image or harness drift invalidates the prior result and requires
a new local run. Broad remains on demand; hosted CI can later invoke the same
four commands without changing the local acceptance record.

The four finite Phase 6 checklist items are satisfied for this owner-approved
scope. This is reproducible Wrapper qualification and handoff evidence, with
downstream Tests/Inspector suite and ISA conclusions still owned by those
components. The frozen P0/P1/P2/P4 checklist and eight-route denominator are
unchanged.

# P0-B classic interface semantics — synthetic 32-bit classic non-pipelined SV profile

Status: read-only factual documentation slice. This file owns no code, config,
roadmap/checklist state, Inspector, RV-Bench content, schema, or gate. It is a
factual prerequisite to the existing P0-B semantics bullet: roadmap Phase 0
bullet 5 (`processorci_wrapper_roadmap.md:131`, "Document allowed
ports/clock/reset, memory address conventions, endianness, mask semantics and
controller expectations") and the ledger P0-B row
(`docs/active-phase0-1-2-4-freeze-ledger.md:8`, which requires documented
allowed electrical/address/mask/controller semantics and records that "full
port/controller semantics, shared contract approval and old-config
compatibility acceptance remain open"). P0-B, Phase 0 and M1 stay open.

Profile: the accepted synthetic 32-bit classic non-pipelined Wishbone SV
profile (ledger P1-A/P1-B/P1-C rows,
`docs/active-phase0-1-2-4-freeze-ledger.md:10-12`: classic non-pipelined edge
monitor T3 `327eadf`, strict addresses `f85d23c`, delayed `a760879`/`cf30f3d`,
seeded `cb68fa0`, split-image `64d6c15`, named classic `6328967` and masked
`777c2df` — all synthetic evidence).

Evidence discipline: every claim below cites the bounded evidence set
(`processorci_wrapper_roadmap.md`, `docs/active-phase0-1-2-4-freeze-ledger.md`,
`core/interface_plan.py`, `core/hdl_process.py`, `internal/memory.sv`,
`internal/memory.vhd`, `tests/test_regression_fixtures.py`,
`docs/wrapper-coordination.md`). Synthetic evidence never substitutes for
real-core evidence (`docs/active-phase0-1-2-4-freeze-ledger.md:7`). No
universal Wishbone contract may be inferred from these fixtures, and
`trace_consistent` plus the signature are trace/smoke evidence only — never
behavioral qualification (`core/hdl_process.py:170-175`,
`core/hdl_process.py:210-215`, `core/hdl_process.py:821-831`,
`tests/test_regression_fixtures.py:173-177`).

## Semantics table

| Aspect | Grounded semantics (sources) | Proven by code + accepted focused fixtures | Merely a configured choice | Unknown / unsupported |
| --- | --- | --- | --- | --- |
| Signals (names/directions/widths) | Responder-side classic Wishbone ports in `internal/memory.sv:14-27`: `clk`, `cyc_i`, `stb_i`, `we_i` (1=write, 0=read), `sel_i[DATA_WIDTH/8-1:0]`, `addr_i[31:0]`, `data_i[DATA_WIDTH-1:0]`, `data_o[DATA_WIDTH-1:0]`, `ack_o`. Harness core-side names `core_cyc`, `core_stb`, `core_addr`, `core_data_in` appear in the second-bus instantiation `core/hdl_process.py:604-612`. Accepted-event fields `port/we/addr/sel/wdata/rdata/cycle` in `tests/test_regression_fixtures.py:215-218,536-542`. Typed plan ports carry `name/direction/width/role/required` (`core/interface_plan.py:16-22`). | The SV responder's port list and widths are code facts; the named classic/masked fixtures exercise `we`, `addr`, `sel=0xF/0xA`, `wdata`, `rdata` and cycles through the real validator (`tests/test_regression_fixtures.py:354-367,522-549`). | `DATA_WIDTH=32` and `MEMORY_SIZE=4096` are parameter defaults (`internal/memory.sv:3-4`); direction/width vocabulary is plan-level (`input`/`output`, positive int: `core/interface_plan.py:12,79-82`). | Full wrapper and fixture core port lists are outside this slice's bounded files. No electrical levels/drive strength are specified anywhere here. |
| Clock / reset | Single `clk` per responder; no reset port exists in either model (`internal/memory.sv:14-27`, `internal/memory.vhd:13-25`). Writes commit on `posedge clk` (`internal/memory.sv:79,133`; `internal/memory.vhd:109-124`); default reads and ACK are combinational/asynchronous (`internal/memory.sv:70-76`; `internal/memory.vhd:95-104`). | Fixtures run one clocked harness; the masked fixture pins per-cycle edge records showing ACK high only at the five completion cycles 16/22/28/34/40 (`tests/test_regression_fixtures.py:551-560`). | Delayed ACK shifts completion to a sampled edge (`internal/memory.sv:90-101`) — a configured responder variant, not a second clock. | Reset polarity/level, reset-during-transaction behavior, and multi-clock interaction are ungrounded here: the roadmap's reset-before/during/after requirement (`processorci_wrapper_roadmap.md:148`) is not satisfied by these files, and the VHDL model has no reset at all. |
| Address unit / base / alignment | `addr_i` is a byte address; the backing store is word-addressed via `addr_i[BIT_INDEX:2]` with wraparound modulo (`internal/memory.sv:29-30,71-72,84-85`; VHDL same truncation, `internal/memory.vhd:47-48,95-99,117-119`). No base/offset register: the hex image loads at word 0 (`internal/memory.sv:58-63`; `internal/memory.vhd:67-80`). Default path performs no alignment/range check (`internal/memory.sv:54-56`). Opt-in `STRICT_ADDRESS_CHECKS` requires `addr_i[1:0]==2'b00` and a 33-bit exclusive-end beat-in-range over the full `DATA_WIDTH/8`-byte span, checked before truncation and including disabled lanes; invalid requests are ineligible for ACK/write and a sampled invalid request emits a fatal diagnostic (`internal/memory.sv:33-53`; `docs/wrapper-coordination.md:158-171`). | Strict-boundary evidence is the accepted `f85d23c` focused fixture: 64-bit bus, 68-byte memory, two-cycle delay; `0x3c` is the last valid beat, `0x40` crosses range even with only low four lanes enabled, `0xfffffffc` crosses the 32-bit boundary, `0x12` fails alignment; each negative reaches its fatal diagnostic before a write ACK (`docs/wrapper-coordination.md:166-171`; `docs/active-phase0-1-2-4-freeze-ledger.md:10-11`). | Strict checks are a per-instance parameter defaulting off (`internal/memory.sv:11`); the normal harness uses the default (`docs/wrapper-coordination.md:184-185`). Legacy silent wrap is a preserved default behavior, matching roadmap bullet 1B's "do not silently wrap in strict mode" (`processorci_wrapper_roadmap.md:155`). | VHDL has no strict or range checking (`internal/memory.vhd:109-124`). Address base relocation, out-of-range behavior beyond the strict fixture, and 64-bit addressing beyond the observed `DATA_WIDTH` lane scaling remain unproven for this profile. |
| Byte lanes / masked writes | `sel_i` has one bit per byte lane (`internal/memory.sv:20`). Writes commit only lanes with `sel_i[j]=1`, mapping `data_i[8j+7:8j]` into word byte `8j+7:8j`, on both timing paths (`internal/memory.sv:79-89,139-149`). Reads ignore `sel_i` and always return the full word (`internal/memory.sv:70-73,166-169`). The accepted masked fixture proves the lane map end-to-end: full write `0xA1B2C3D4` (sel `0xF`, cycle 16), masked overwrite sel `0xA` value `0x11223344` (cycle 22), readback `0x11B233D4` (cycle 28) (`tests/test_regression_fixtures.py:536-542`; `docs/wrapper-coordination.md:138-141`); a negative control that bypassed the delayed byte mask returned `0x11223344` and failed at accepted event index 2 (`docs/wrapper-coordination.md:148-151`). | SV masked-write/readback behavior through the real validator with exact accepted-event comparison, including preserved unselected bytes (`tests/test_regression_fixtures.py:491-549`). | The lane mapping is fixed code, not a parameter; `sel_i` width follows `DATA_WIDTH/8` (`internal/memory.sv:20`). | Endianness beyond the observed lane behavior is unsupported: no endian parameter or knob exists in `internal/memory.sv`, `internal/memory.vhd` or the validator. Subword read placement is unimplemented (full-word reads only). The VHDL model has no `sel_i` port and writes whole words — it "ignores byte enables" (`internal/memory.vhd:13-25,109-124`; `docs/wrapper-coordination.md:229`). |
| ACK / request / response timing, cancellation | Default zero-delay path: `ack_o = cyc_i && stb_i` combinationally, read data asynchronous, write commits at the next edge — one-cycle accept-and-acknowledge (`internal/memory.sv:65-89`; `internal/memory.vhd:95-104,109-124`). Opt-in `ACK_DELAY_CYCLES>0` implements the classic non-pipelined contract: one outstanding request with fields held until ACK; capture at rising edge N; ACK high immediately before rising edge N+D (the single completion edge); byte-masked write commits exactly once at completion; deasserting `cyc_i`/`stb_i` before the response cancels the request without write or ACK; the next edge can capture a new request (`internal/memory.sv:5-9,92-101,133-174`). Delayed ACK is gated by both request controls so an idle bus is never acknowledged — a cancellation defect corrected in `bb23992` (`docs/wrapper-coordination.md:83-93`). Seeded mode draws waits 1..bound via xorshift32, advancing only on the accepting ACK edge; withdrawal/idle preserve the next draw; seed requires positive delay or elaboration fails (`internal/memory.sv:12,66-67,112-131,175-178`; `docs/wrapper-coordination.md:193-196`). | Named classic fixture: counts (response, accepted, completion) = (4,4,1), monitor and oracle pass, readback `0xA1B2C3D4` observed, final event is the `0xFC`←`0xC0DEF00D` tohost write; an injected extra write keeps signature+monitor passing but fails the exact plan (`directed_failed`, oracle divergence at index 3, counts (5,5,1)) (`tests/test_regression_fixtures.py:338-378`). Masked fixture: (5,5,1), monitor port count `(('core',5),)`, WB-edge ACK only at completion cycles; extra write diverges at index 4 (`tests/test_regression_fixtures.py:491-576`). Seeded split-port timing: requests held from cycle 12, one completion per port at cycle 16; seeded write ACK at edge 13 and read ACK at edge 18 with data `0x12345678`, reproducible across two runs (`docs/wrapper-coordination.md:108-110,198-205`). | Delay/seed/strict are per-instance parameters the harness passes only when `WRAPPER_MEMORY_ACK_DELAY_CYCLES` is defined; production default remains zero-delay combinational ACK (`docs/wrapper-coordination.md:104-108`). Edge tracing is enabled only for explicitly named workloads and non-VHDL (`core/hdl_process.py:323-324`). | `trace_consistent`/`ordered`/`complete` are trace-level only — no expected address/data/mask or one-response invariant (`core/hdl_process.py:161-216,821-831`). Error/err responses, bus backpressure from the core side, and pipelined variants are not modeled. The exact `WB_EDGE` record field layout lives in the harness C++ outside this slice; only the test-side assertions are cited. |
| Unified / split roles vs physical storage | Plan roles are an explicit closed set `{instruction, data, unified, clock, reset, other}` (`core/interface_plan.py:13`); a binding must match core/wrapper role exactly, and nothing is inferred or rendered (`core/interface_plan.py:1-5,137-139`). Validator storage knobs are separate flat parameters: `second_memory=False`, `data_memory_width=32` (multiple of 32), `data_memory_file` requires `second_memory=True` and non-VHDL (`core/hdl_process.py:260,270,300-303,727-729`). Declared interface vs legacy flag: `second_memory=True` follows the declared Dual interface despite `two_memory=false` (`docs/wrapper-coordination.md:497`); actual role topology resolves legacy `two_memory` conflicts without inferring RAM count (`docs/active-phase0-1-2-4-freeze-ledger.md:14`). | Split-port evidence is accepted for synthetic SV only: delayed split-port test with stable requests at cycles 12/14 and exactly one completion per port at cycle 16 (`docs/wrapper-coordination.md:108-110`); split-image `64d6c15` (`docs/active-phase0-1-2-4-freeze-ledger.md:11`). The named classic/masked fixtures run a single `core` port (`tests/test_regression_fixtures.py:548`). | Which role labels an integration declares is an explicit input; `second_memory`/width/file are caller-chosen validator parameters. | Physical backing arrangement (one RAM vs two, image unification/merge) is unresolved — P4-B keeps "physical storage and broader parameter behavior" open (`docs/active-phase0-1-2-4-freeze-ledger.md:18`). Role inference from observed ports is P2-A work, not established here; the VHDL path cannot use a separate data memory file at all (`core/hdl_process.py:302-303`). |
| Controller tie-offs / defaults | Roadmap rule: no unsupported signal connection may quietly become an unreported constant; any forced tie-off needs documented reason, width and safety proof (`processorci_wrapper_roadmap.md:119`). The v1 plan preflight enforces this at the contract level: required core inputs and required wrapper outputs must have bindings, unknown/duplicate/mismatched signals produce explicit issues, and only `identity` operations over `wishbone-classic` are accepted (`core/interface_plan.py:62-67,89-90,101-148`). Harness-level tie-off example: the high-instruction-memory instance forces `we_i=1'b0`, `sel_i=4'b1111`, `data_i=32'b0` and offsets `addr_i` by `+4` (`core/hdl_process.py:598-614`). Validator defaults: `simulation_mode='compatibility'` keeps the historical Verilator command byte-for-byte, `strict` is an explicit opt-in that omits unreviewed built-in controls; `directed_workload=None` by default; VHDL standard defaults to `08` (`core/hdl_process.py:271,274,284-299,351,666-717`). Responder defaults: zero delay, no strict checks, no seed (`internal/memory.sv:5-13`). | Compatibility-command stability and the strict omission list are code facts; the named directed profiles are opt-in by explicit workload ID and never inferred from HDL flags or simulation content (`core/hdl_process.py:783-795`). | All listed defaults are configured choices, reviewed per increment; directed edge tracing requires a named workload (`core/hdl_process.py:323-324`). | "Controller expectations" (core master holds `cyc`/`stb` and fields until ACK, one outstanding request) are responder assumptions proven only on synthetic fixtures (`internal/memory.sv:8-9,92-101`; `docs/wrapper-coordination.md:83-85,136-138`). Real-core controller compatibility is unproven; no tie-off in the wrapper template itself is grounded within this slice's files. |
## Contract scope: three distinct layers

1. **`InterfaceSpec` direct-plan v1 (internal preflight).** `core/interface_plan.py`
   validates a typed direct mapping only: schema `interface-spec/v1`, protocol
   `wishbone-classic`, plan schema `connection-plan/v1`, `identity` operations
   only, explicit direction/width/role agreement and required-port bindings; it
   infers nothing and renders no HDL (`core/interface_plan.py:1-5,52-55,62-67,
   89-90,112-114,131-148`). Accepted as an internal P0-B prerequisite
   (`451ced6`, `docs/active-phase0-1-2-4-freeze-ledger.md:8`). It is not a
   published shared schema.
2. **Legacy flat config compatibility (current production).** Production
   `main.py` still reads legacy flat configs
   (`docs/wrapper-coordination.md:18-19,73-75`); the validator's flat keyword
   surface (`files_list`, `include_flags`, `extra_flags`, `second_memory`, …)
   is that compatibility path (`core/hdl_process.py:252-276`). Preserved
   legacy omission/null capture `2dfb007` is an accepted prerequisite, but
   old-config compatibility acceptance remains open
   (`docs/active-phase0-1-2-4-freeze-ledger.md:8`).
3. **Neutral `core-config/v1` 1.1.0 (intended standard).** The neutral
   `core-config/v1` 1.1.0 remains the intended standard across ProcessorCI
   (`docs/active-phase0-1-2-4-freeze-ledger.md:23`); the shared revision 1.1.0
   is the target and the Wrapper flat-input production path requires a
   reviewed CFG-02 migration (`docs/wrapper-coordination.md:29-31`). The
   accepted neutral projection (`ee66d0b`) is a pure shadow-input prerequisite
   only; production `main.py` is unchanged and no production `core-config/v1`
   parsing or resolver switch is authorized before CFG-02 consumer comparisons
   (`docs/wrapper-coordination.md:56-75,411`).

This document adds no schema and no mandatory gate. It is factual background
for the existing P0-B semantics bullet; full port/controller semantics, shared
contract approval and old-config compatibility acceptance remain open
(`docs/active-phase0-1-2-4-freeze-ledger.md:8`), and P0-B, Phase 0 and M1 stay
open (`docs/active-phase0-1-2-4-freeze-ledger.md:3,23`).

## Evidence boundaries (do not over-read this table)

- **Synthetic only.** Every fixture above is synthetic; the directed pass
  reason itself says "not real-core qualification"
  (`core/hdl_process.py:804-805`). Real-core failure baseline, curated breadth
  and first architectural divergences remain open
  (`docs/active-phase0-1-2-4-freeze-ledger.md:7,12`). Do not infer a universal
  Wishbone contract from these fixtures.
- **Signature and `trace_consistent` are not behavioral qualification.**
  Signature success is smoke-only; trace consistency checks ordered cycles and
  an end-of-sim marker and explicitly checks no expected address/data/mask or
  one-response handshake invariant
  (`core/hdl_process.py:161-216,821-847`;
  `tests/test_regression_fixtures.py:168-221,251-315`). A signature pass can
  coexist with a wrong extra transaction (`tests/test_regression_fixtures.py:
  251-336`).
- **Production VHDL directed validation is unsupported.** VHDL signature
  success is smoke-only; the production directed validator reports
  `unsupported` because it lacks equivalent response-edge evidence
  (`core/hdl_process.py:516-538,552-556`). A separate synthetic test-side
  SV/GHDL store/load response prefix `4da30b3` and test-only four-event
  tohost comparison `f3e36b8` are accepted; neither changes that production
  status. The VHDL Memory model acknowledges
  combinationally, ignores byte enables and has no strict-address or delay
  parameters (`internal/memory.vhd:95-124`;
  `docs/wrapper-coordination.md:229`).
- **Other bus families are unqualified.** Classic evidence does not qualify
  other protocols (`docs/active-phase0-1-2-4-freeze-ledger.md:10`); no general
  AXI/AXI-Lite/AHB/custom adapter qualification is claimed
  (`docs/active-phase0-1-2-4-freeze-ledger.md:17`), even though adapter files
  are compiled into the SV harness (`core/hdl_process.py:649-656`).
- **Ambiguities reported, not resolved.** The `WB_EDGE` record field layout and
  the harness reset sequence are defined in `internal/soc_main.cpp` /
  `internal/verification_top.sv`, outside this slice's bounded evidence; only
  the test-side assertions are cited. Any semantics not grounded above are
  unknown here.

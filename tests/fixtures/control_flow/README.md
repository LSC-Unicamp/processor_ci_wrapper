# control_flow fixture — SYNTHETIC bounded branch/jump response-aware workload

## Origin / provenance
**SYNTHETIC fixture.** A hand-written, model-free, explicitly non-ISA bus-master
state machine created for WRAP-01 / M1. No external core commit, RTL repo,
Ollama, or network access is required. It is not a RISC-V core, it implements
no ISA branch/jump instruction, and it carries no ISA or production
directed-pass claim.

## Purpose
Test-side, response-aware evidence for the branch/jump part of the M1
workload set: a bounded synthetic workload whose control flow is selected by
returned memory words, exercised through the real Verilator split-backing-store
harness (`second_memory=True`, separate core/data hex images) and checked by
the independent `wishbone_response_monitor` and `transaction_oracle` modules.
A single negative mutation (`INJECT_WRONG_BRANCH`) proves the oracle detects a
wrong branch decision while the legacy signature path is unaffected.

## Control-flow plan (byte addresses, sel = 4'hF full word)
All traffic uses the `data_mem` port; the `core` port stays idle throughout.

| Cycle | Port      | Transfer |
|-------|-----------|----------|
| 12 | data_mem | word read at `0x20`; the returned condition word's bit 0 selects the branch: 1 → taken path `0x40`, 0 → fallback path `0x24` |
| 14 | data_mem | word read at the selected path (`0x40` taken / `0x24` fallback); the returned word is the explicit jump target |
| 16 | data_mem | word read at the jump target supplied by the cycle-14 response (`0x60` in the pinned images) |
| 18 | data_mem | accepted signature write `0x3C` <- `5` (legacy harness signature) |
| 20 | data_mem | accepted final tohost write `0xFC` <- `0xC0DEF00D`, then idle |

The branch choice and the jump target are both determined by returned memory
words: no constant target path exists in the fixture. The word read at the
jump target (`0x60`) is not used for further control flow; the workload is
bounded and ends after the two writes.

## Memory images
Word-addressed hex lines as accepted by the internal `Memory` (`$readmemh`);
word index N is byte address `4*N`.

Data image (`data.hex`, loaded into the split harness `SecondMemory`):

| Word | Byte addr | Value | Role |
|------|-----------|-------|------|
| `@08` | `0x20` | `00000001` | condition word; bit 0 = 1 → branch TAKEN |
| `@09` | `0x24` | `00000060` | fallback path word; jump target `0x60` |
| `@10` | `0x40` | `00000060` | taken path word; jump target `0x60` |
| `@18` | `0x60` | `DEADBEEF` | jump-target word; read but unused |

Core image (`core.hex`): the core port is idle for the whole run, so the core
image content is never read; it carries a single documented placeholder word.

## Negative mutation
`-DINJECT_WRONG_BRANCH` changes ONLY the branch decision: it inverts the
taken/fallback selection computed from the SAME first response, so the run
reads fallback `0x24` at cycle 14 instead of taken `0x40`. Because the image
word at `0x24` is also `0x60`, the jump target, target read (`0x60`),
signature write (`0x3C` <- `5`) and tohost write (`0xFC` <- `0xC0DEF00D`) are
unchanged, so the run still reaches the same real legacy signature. The
independent positive plan must fail at the branch-address event (index 1,
field `addr`: expected `0x40`, observed `0x24`), and the response monitor must
remain valid with the same five completions.

## Files
- `processorci_top.sv` — the wrapper / `processorci_top` source.
- `README.md` — this manifest.

## Expected validation result (`core.hdl_process.validate_wrapper_simulation`)
Both variants run with `second_memory=True`, both images, `TRACE_WB_EDGES=1`
and `simulation_cycles=32`:

| Field | Positive | Negative |
|-------|----------|----------|
| status | `pass` | `pass` (signature still found) |
| smoke_only | `True` | `True` |
| signature_found | `True` | `True` |
| directed_validation.status | `unknown` | `unknown` (no directed promotion) |
| monitor | pass, 5 completions | pass, 5 completions |
| oracle vs positive plan | pass, exact count 5 | fail at index 1 (`addr`) |

## Limitations
- Synthetic only: exercises trace instrumentation and the branch/jump oracle,
  not protocol compliance, not a real core, and not RISC-V branch/jump ISA
  correctness. This is not M1 closure.
- The fixture performs no self-printing; the only signature-looking line in a
  run is produced by the harness from the real accepted data_mem write. There
  is no direct memory mutation outside the accepted bus writes.
- The workload is bounded and open-loop: five fixed transfers, no interrupts,
  no error responses, no wait states (zero-delay responder). The branch
  decision is a single-bit function of a returned word, not an ISA decode.
- The monitor/oracle checks are trace-level evidence. A `pass` here never
  promotes `directed_validation`, never clears `smoke_only`, and is not a
  behavioral or production validation claim.

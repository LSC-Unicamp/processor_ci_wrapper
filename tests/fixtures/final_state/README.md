# final_state fixture — SYNTHETIC bounded final-memory-state workload

## Origin / provenance
**SYNTHETIC fixture.** A hand-written, model-free split bus-master state
machine created for WRAP-01 / M1. No external core commit, RTL repo,
Ollama, or network access is required. It is not a real core and carries no
ISA or production directed-pass claim.

## Purpose
Test-side, response-aware evidence for the frozen final-state/load-store M1
criterion: a bounded synthetic workload whose complete final memory state is
known a priori, exercised through the real Verilator split-backing-store
harness (`second_memory=True`, separate core/data hex images) and checked by
the independent `wishbone_response_monitor` and `transaction_oracle` modules.
A single negative mutation (`INJECT_WRONG_FINAL`) proves the oracle detects a
wrong final-state write payload while the legacy signature path is unaffected.

## Transfer plan (byte addresses, sel = 4'hF full word)
| Cycle | Port(s) | Transfer |
|-------|---------|----------|
| 12 | core + data_mem (simultaneous) | word read at `0x20` (core image `0xA1B2C3D4`, data image `0x11223344`) |
| 14 | data_mem | full write `0x24` <- `0xDEADBEEF` |
| 16 | data_mem | full readback of `0x24` |
| 18 | data_mem | accepted signature write `0x3C` <- `5` (legacy harness signature) |
| 20 | data_mem | accepted final tohost write `0xFC` <- `0xC0DEF00D`, then idle |

Memory images are word-addressed hex lines as accepted by the internal
`Memory` (`$readmemh`): core image `@08` = `A1B2C3D4`, data image `@08` =
`11223344` (word index 8 = byte address `0x20`).

## Negative mutation
`-DINJECT_WRONG_FINAL` changes ONLY the cycle-14 data write payload to
`0xDEADBE00`. The address, handshake, signature write (`0x3C` <- `5`) and
tohost write (`0xFC` <- `0xC0DEF00D`) are unchanged, so the run still reaches
the same real legacy signature. The independent positive plan must fail at
the first wrong event (index 1, field `wdata`) and the cycle-16 readback must
observe `0xDEADBE00`.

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
| monitor | pass, 6 completions | pass, 6 completions |
| oracle vs positive plan | pass, exact count 5 | fail at index 1 (`wdata`) |

## Limitations
- Synthetic only: exercises trace instrumentation and the final-state oracle,
  not protocol compliance, not a real core, and not ISA coverage.
- The fixture performs no self-printing; the only signature-looking line in a
  run is produced by the harness from the real accepted data_mem write. There
  is no direct memory mutation outside the accepted bus writes.
- The workload is bounded and open-loop: five fixed transfers, no branches,
  no interrupts, no error responses, no wait states (zero-delay responder).
- The monitor/oracle checks are trace-level evidence. A `pass` here never
  promotes `directed_validation`, never clears `smoke_only`, and is not a
  behavioral or production validation claim.

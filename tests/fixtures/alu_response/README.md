# alu_response fixture — SYNTHETIC bounded response-driven ALU/data-path workload

## Origin / provenance
**SYNTHETIC fixture.** A hand-written, model-free, explicitly non-ISA bus-master
state machine created for WRAP-01 / M1. No external core commit, RTL repo,
Ollama, or network access is required. It is not a RISC-V core, it implements
no ISA arithmetic instruction, and it carries no ISA or production
directed-pass claim.

## Purpose
Test-side, response-aware evidence for the ALU/data-path part of the M1
workload set: a bounded synthetic workload whose written value is the 32-bit
sum computed from two returned memory operand words, exercised through the
real Verilator split-backing-store harness (`second_memory=True`, separate
core/data hex images) and checked by the independent
`wishbone_response_monitor` and `transaction_oracle` modules. A single
negative mutation (`INJECT_WRONG_ALU`) proves the oracle detects a wrong
arithmetic result while the legacy signature path is unaffected.

## ALU/data-path plan (byte addresses, sel = 4'hF full word)
All traffic uses the `data_mem` port; the `core` port stays idle throughout.

| Cycle | Port      | Transfer |
|-------|-----------|----------|
| 12 | data_mem | word read at `0x20`; the returned word is operand A (7), captured into a 32-bit register at the ACK edge |
| 14 | data_mem | word read at `0x24`; the returned word is operand B (11), captured into a 32-bit register at the ACK edge |
| 16 | data_mem | write `0x28` <- A + B: the 32-bit sum expression of the two captured response registers (18), not a pinned constant |
| 18 | data_mem | readback of `0x28`; the response must return the computed sum, not the preloaded sentinel word |
| 20 | data_mem | accepted signature write `0x3C` <- `5` (legacy harness signature) |
| 22 | data_mem | accepted final tohost write `0xFC` <- `0xC0DEF00D`, then idle |

Both operands are determined by returned memory words captured on their
actual ACK responses: no constant-operand path exists in the fixture. The
readback proves the computed write landed (the sentinel word is overwritten);
the workload does not branch on the readback and is bounded — it ends after
the two writes.

## Memory images
Word-addressed hex lines as accepted by the internal `Memory` (`$readmemh`);
word index N is byte address `4*N`.

Data image (`data.hex`, loaded into the split harness `SecondMemory`):

| Word | Byte addr | Value | Role |
|------|-----------|-------|------|
| `@08` | `0x20` | `00000007` | operand A = 7 |
| `@09` | `0x24` | `0000000B` | operand B = 11 |
| `@10` | `0x28` | `DEADBEEF` | sentinel overwritten by the computed write; a readback returning `DEADBEEF` would prove the write never landed |

Core image (`core.hex`): the core port is idle for the whole run, so the core
image content is never read; it carries a single documented placeholder word.

## Negative mutation
`-DINJECT_WRONG_ALU` changes ONLY the arithmetic: the sum expression adds one,
so the computed write at cycle 16 carries `19` instead of `18` and the cycle-18
readback shows `19`. Operand reads (`0x20` -> 7, `0x24` -> 11), addresses,
`sel`, handshake, signature write (`0x3C` <- `5`) and tohost write
(`0xFC` <- `0xC0DEF00D`) are unchanged, so the run still reaches the same real
legacy signature. The independent positive plan must fail first at the computed
write (index 2, field `wdata`: expected `18`, observed `19`), the readback
event must show the wrong value, and the response monitor must remain valid
with the same six completions.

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
| oracle vs positive plan | pass, exact count 6 | fail at index 2 (`wdata`) |

## Limitations
- Synthetic only: exercises trace instrumentation and the response-driven
  arithmetic oracle, not protocol compliance, not a real core, and not RISC-V
  ALU ISA correctness. This is test-side ALU-like wiring evidence, not
  reusable production promotion and not M1 closure.
- The fixture performs no self-printing; the only signature-looking line in a
  run is produced by the harness from the real accepted data_mem write. There
  is no direct memory mutation outside the accepted bus writes.
- The workload is bounded and open-loop: six fixed transfers, no interrupts,
  no error responses, no wait states (zero-delay responder). The arithmetic
  is a single 32-bit addition of two returned words, not an ISA decode or a
  full ALU operation set.
- The monitor/oracle checks are trace-level evidence. A `pass` here never
  promotes `directed_validation`, never clears `smoke_only`, and is not a
  behavioral or production validation claim.

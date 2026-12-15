# Current Wrapper directed probes

Wrapper qualification exercises wrapper wiring, bus responses and completion
with small, explicit programs. Architectural Test Suite execution belongs to
ProcessorCI Tests. Wrapper's old architectural-test runner chain and its
receipt-only pytest checks have been removed from the current tree. Frozen
checklist entries, saved receipts, and static reference fixtures remain at
their recorded paths; their original commands are reproducible from the
checkout named in each receipt. This change does not reinterpret their results
or add a gate.

The local five-word [case package](../tests/fixtures/wrapper_directed_load_store.json)
uses the same source, identity, ISA, entry and sparse `segments` fields as
ProcessorCI Tests packages, with a Wrapper-specific ordered-bus oracle and
completion. Its [assembly source](../tests/fixtures/wrapper_directed_load_store.S)
is an audit view of the checked machine words; no cross-tool compilation is
claimed for that source. The package declares an initial data word of 5 at
`0x100`, then requires a read at `0x100`, a write at `0x104`, and a completion
write at `0x3c`, all with value 5. The test compares observed bus events to
that ordered plan and reports the first mismatch. A matching terminal write
or a validator signature alone is insufficient for this directed result.

The [real-core pair test](../tests/test_p1d_real_core_load_store_pair.py)
constructs the CV32E40S memory harness locally and uses the current Wrapper
validator. It no longer imports an architectural-test package or runner. The
NEORV32 side uses the same program and expected events. The current
qualification tiers retain their six protocol fixtures and the PicoRV32 and
NEORV32 wiring-mutation matrices. Their quick, protocol and core commands are
in the [script catalog](../scripts/commands.md).

| Wrapper concern formerly exercised by the historical suite | Current local probe |
| --- | --- |
| Reset and fetch address | `pico_fetch_candidate.py` with explicit reset bases and completed epochs |
| Control flow and final register state | `pico_control_small.py` and `pico_alu_raw_qualify.py` |
| Byte and halfword writes, read data and masks | `pico_subword_small_qualify.py` with first-mismatch data and GPR checks |
| Held requests, delayed ACK and response order | Six current protocol fixtures in `tests/test_p6_current_protocol_fixtures.py` |
| Real-core wiring and terminal effects | PicoRV32 and NEORV32 mutation matrices, plus the local CV32E40S/NEORV32 package pair |

This maps concerns to Wrapper-directed checks; it does not claim instruction
set coverage equivalent to the retired suite. ProcessorCI Tests retains that
responsibility.

One isolated CV32E40S run on this checkout compiled and executed the local
case: the independent observer saw read `0x100=5`, write `0x104=5`, and write
`0x3c=5` at cycles 26, 30 and 32. Both subprocesses exited zero and the
directed first-mismatch field was null. The production validator reported
`pass` as signature smoke only, so the ordered bus comparison is the separate
wrapper-specific evidence. The raw run remains under
`/tmp/wrapper-custom-cv32-probe-20261215`. A final opt-in paired invocation
passed both CV32E40S and NEORV32 with this same sparse package and ordered
event plan; its local report is
`/home/gabcro/orca/artifacts/wrapper-custom-pair-final-20261215/pair.json`.
Neither local run qualifies ISA behavior or a general wrapper route.

The local qualification commands passed after retiring the runner chain:
quick (54 tests and seven subtests), protocol (six live fixtures), and core
(PicoRV32 and NEORV32 matrices, with their selected wiring faults detected).
Pytest collected 1,410 current tests without an import error. The full broad
suite was not rerun for this deletion and test migration; the focused tiers
and the paired real-core run cover the changed behavior.

The paired invocation is:

```sh
RUN_WRAPPER_DIRECTED_REAL_CORES=1 WRAPPER_DIRECTED_ROOT=/tmp/wrapper-directed-RUN \
  python3 -m pytest -q tests/test_p1d_real_core_load_store_pair.py -k real_core_pair
```

Wrapper tests should follow this boundary: a small explicit source or image,
declared supported ISA and initial memory, an independent ordered bus or
response oracle, a bounded completion condition, and a mutation when a wiring
failure would otherwise escape the oracle. Keep the program and expected
effects local to Wrapper; ProcessorCI Tests owns broad ISA suites and reference
model comparisons.

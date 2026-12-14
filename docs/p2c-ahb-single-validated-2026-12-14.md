# AHB-Lite Single staged validator checkpoint

Foundation: Wrapper `7f219aa`. This is a high-risk executable increment for
the exact selected 32-bit AHB-Lite NONSEQ SINGLE profile. It adds a
production-owned validator and immutable SV/VHDL core/bench fixtures; it does
not change `main.py`, the frozen checklist or the ledger. The coordinating
public-route change must invoke
`validate_staged_ahb_single(candidate, validation_root, is_vhdl=...,
source_files=...)` before candidate promotion.

The validator requires exactly one actual selected source file with the
byte-for-byte pinned response-checking fixture content. It also pins the
staged generated wrapper, adapter and independent bench bytes. The SV
candidate SHA-256 is
`878c866806589e6657a141f86b1266c152d1855bc588f6cc3aab86143932f77d`;
the VHDL candidate SHA-256 is
`4e8096e9ce305bd28d20be3eb7307ec381eb3433c536cd42483dfad4d2350546`.
Any changed source, candidate, adapter, bench, extra source or nonregular file
rejects before the build. The staged candidate and actual selected source are
compiled together; the fixture copy is only an expected-content pin. The
validator requires 12 GiB available memory, 4 GiB free temporary space,
serial compilation and a bounded subprocess timeout.

Focused command:

```text
python -m pytest -q tests/test_p2c_ahb_single_validated.py --basetemp=/tmp/wrapper-p2c-ahb-focused-20261214
3 passed in 5.65s
```

The selected public generator's existing real renderer produced both pinned
candidates; the focused generation helper mocked only source preprocessing
and the older generic simulation call. The new validator then ran real HDL
tools. The SV compile/run passed one held three-sample read, one delayed ACK,
the checked `0xA5C31D72` CPU response and terminal completion. The SV
compile measured 5.25 s and 398,976 KiB peak process RSS; its run measured
3,864 KiB, and validation scratch was 848,244 bytes. VHDL analysis,
elaboration and run passed the equivalent result, with 7,688/8,644/12,440
KiB peak RSS and 4,514 scratch bytes. Exact argv, stdout/stderr, status and
GNU Time records are retained in the focused run's `validation/result.json`
files. The third test rejects an unpinned selected source before making a
validation directory. Syntax and diff checks passed.

This is one fixture-specific, one-read delayed-response result per language,
not a general AHB implementation or Phase 4 claim. The coordinator must wire
the validator into the staged public selection, then check two identical
validated public promotions and one rejected-verdict known-good preservation
case before P2-C can be called complete for this profile. Other source
programs, writes, resets, bursts and error responses remain outside this
fixture.

# Small T01 reset guard and real matrix route — 2026-12-13

An independent frozen-clause review found that the first T01 run logged only
the later reasserted reset. The selected private PicoRV32 candidate now has
an opt-in HDL observer at every triggered rising edge while reset is low. It
prints the CORE request fields and fatals on a reset-time write. The initial
held reset and later two-edge reassertion use the unchanged pinned harness;
normal fetch commands omit this observer. The frozen checklist is unchanged.

The first guarded Verilator compile and run both exited zero. Its
[raw stdout](p1c-pico-fetch-reset-guard-first-attempt-2026-12-13.stdout.gz)
has SHA-256 `43369e8c9d96a2b0f225dadcacaf5e0f26d1a8f7d161631ce5cbe42b2ace1b33`.
The [first decision](p1c-pico-fetch-reset-guard-first-attempt-2026-12-13.json)
has SHA-256 `96fdd39471ff82cc6567191f5a7ad7fbd14c930784f80b829ae207269180a1a4`;
it failed only because the test oracle expected seven observer rows. Verilator
does not trigger the observer on the harness's first initialization
evaluation. The trace has four later initial-reset rows `0,0,0`, then two
reassertion rows `1,1,0` and `0,0,0`. The unchanged compiled `$fatal` guard
would reject a write on any observed reset rising edge. The corrected
[saved replay](p1c-pico-fetch-reset-guard-saved-replay-2026-12-13.json)
has SHA-256 `b55839d377dd08951b866229fc4ea2a09f9fceab7a674286090308423587abc2`
and passes the same raw trace without another HDL run.

At the feature checkpoint, the public
[one-case matrix manifest](p1c-small-matrix-reset-manifest-2026-12-13.json)
selected `pico_fetch_mode=reset_reassert` and the exact candidate SHA-256.
One fresh isolated Verilator compile/run passed through the assembled matrix.
The [matrix report](p1c-small-matrix-reset-report-2026-12-13.json) SHA-256 is
`de0e23e4f01d48bf553566012e6146814508f8a85efa82df6dd95b043f1245c4`;
its [delegated case receipt](p1c-small-matrix-reset-case-2026-12-13.json)
SHA-256 is `656d1bf9695b68c6c60567b1206dba71e5998839b31995095a34c4d80807319e`.
The raw stdout archive was byte-identical to the first guarded run, so one
archive is retained. The matrix reports `directed`, no first failure, and
no first mismatch. Compile/run elapsed time was 5.447/0.004 s; its case
receipt retains resource preflight, source pins, argv, RSS and scratch.

Across the guarded trace, 31 accepted Wishbone events pair with 31 completed
responses. There is no reset-time write; each active epoch fetches the exact
six-word program, completes the read/write/read sequence and one `0x3c=5`
terminal store, and has terminal x1/x2/x3 values `0x100/5/5`. Missing the
second reset edge fails the saved oracle. The direct feature checks passed
14 pure cases across the fetch and matrix modules, plus syntax and diff checks.
This is one selected T01 schedule and one real matrix integration case, not
general reset or wrapper topology qualification. ACT is reserved for later
ProcessorCI tests.

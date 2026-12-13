# Small selected candidate matrix routing — 2026-12-13

The opt-in Wrapper-local matrix now routes explicit candidate path and SHA-256
cases to the existing PicoRV32 Single fetch, subword and control-flow
qualifiers, as well as the previously accepted ALU/RAW wait, NEORV32 split,
and synthetic bus profiles. Fetch has exactly three selected modes: zero
reset PC, `0x80` reset PC and zero-PC reset reassertion. ALU/RAW continues to
select its workload and wait profile explicitly. Unknown or misplaced options
fail before a delegated run. Each case receives a separate output directory
and reports `directed`, `failed` or `unsupported` with its first mismatch;
the matrix does not turn a signature-only result into `directed`.

This increment changed only the matrix and its focused pure test. Seven
matrix controls passed, including dispatch of the three fetch modes, subword
and control flow into separate roots, preservation of a delegated first
mismatch, and rejection of an unsupported fetch mode before launch.
`py_compile` and `git diff --check` passed. No HDL process, ACT package,
production default, frozen checklist or ledger was changed. The individual
fresh simulation receipts remain the behavioral evidence; this source-only
routing check does not assert a new full-matrix simulation pass or close P1-C.

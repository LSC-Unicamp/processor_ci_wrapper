# P2-C opt-in expected wrapper digest

This bounded public generation change starts from Wrapper foundation
`49e574e3404ff108b63dd2303c9fbb37fdd106ec`. A caller can supply
`expected_wrapper_sha256` to `build_wrapper` or
`--expected-wrapper-sha256` to the generation CLI. The input must be exactly
64 lowercase hexadecimal characters. Invalid values and use with typed,
pinned overlay, or F03x checked binding routes fail before staging.
The model-free `--validate` route rejects the generation-only flag.

For a legacy generated candidate, the existing staged validation and
candidate-integrity checks run first. Immediately before `os.replace`, the
public route reads the staged regular wrapper once without following a final
symlink and compares those bytes with both the validator snapshot, when
present, and the caller's expected digest. A mismatch leaves the known-good
destination untouched. When the option is omitted, the existing successful
output bytes and promotion behavior are unchanged. The typed receipt's
independent wrapper SHA check remains in place.

The focused mocked public-route control promotes exact bytes with the
expected digest and with the option omitted. A wrong digest rejects after
validation and preserves known-good bytes. Malformed and inapplicable values
reject before file reads or staging; the CLI forwarding and `--validate`
refusal are covered. Fifty directly implicated pure tests and 62 subtests
passed. No model, HDL compiler, or simulator ran.

This is an opt-in output-byte assertion supplied by the caller, not a proof
that legacy generation is deterministic or that the caller chose the correct
expected bytes. The final digest read and `os.replace` are separate
operations; the check-to-replace race remains. Consumed include completeness
and broader known-good reproduction remain open. P2-C stays **Open**.

The unrelated pinned legacy capture suite still has a VexRiscv source-gap
failure on the unchanged foundation; its absolute wrapper paths also differ
in this isolated worktree. This slice leaves that fixture unchanged.

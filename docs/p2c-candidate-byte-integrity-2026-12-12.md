# P2-C staged wrapper candidate integrity

This bounded change starts from Wrapper foundation
`799d55d428bdc6b832bb4443e4aebbd9aa5c7b48`. The public generation
route passes a candidate snapshot collector to its renderer. For each of the
three render branches—generated SV/VHDL, pinned SV overlay, and pinned VHDL
overlay—the staged wrapper must be an existing regular file immediately
before `simulate_to_check`. Its SHA-256 is read without following a final
symlink, and the same condition and bytes are checked after the validator
returns. Immediately before `os.replace`, the public route checks the
recorded candidate bytes again. A changed, removed, or symlink-replaced
candidate raises and preserves the known-good output.

The focused mocked public-route matrix exercises generated SV and VHDL,
pinned SV overlay, and pinned VHDL overlay with one unchanged control and four
adversarial variants each: mutation, removal, symlink replacement during
validation, and a later byte change before promotion. The unchanged controls
promote exactly the original candidate bytes. The validation call arguments
and successful legacy output bytes are unchanged. Tests that replace
`_build_wrapper` directly remain synthetic staging tests and do not make a
validator call; the new snapshot is collected by the real render branches.

The directly implicated pure suite passed 90 tests and 79 subtests. Syntax
and diff checks passed. No model, HDL compiler, or simulator ran. The final
digest read and `os.replace` are separate operations, so a concurrent
check-to-replace race remains. Complete consumed-include closure, legacy
expected candidate digest, and broader known-good regeneration also remain
unproved. P2-C stays **Open**.

# P2-C private source copy checkpoint

The explicit `--source-tree-integrity` route now reads its selected unprepared
SystemVerilog source files from a private bounded copy. The original root is
hashed before copying. Each copied file is opened through no-follow directory
descriptors and must match its recorded digest. The builder compares both the
original and private trees before promotion. Selected source names,
`include_dirs`, and `include_files` must be confined relative paths; nonempty
extra flag lists are unsupported for this route. The omitted flag keeps its
existing source path and behavior.

In a public-route pure test, preprocessing and the validator receive private
source paths. A validator callback changes an unlisted nested header in the
original tree; the private header remains at its validated bytes, the final
original-tree check rejects, and the known-good wrapper remains. An unchanged
control promotes the exact candidate. The directly implicated source-tree and
candidate-integrity suites pass 10 tests and 27 subtests. Syntax and diff
checks pass; no HDL tool or simulator ran.

This is a bounded in-tree input snapshot, not a complete consumed-include
manifest. A source macro or preprocessing output may still refer to an
out-of-tree or generated include, which this profile does not prove or pin.
An external process with the same user ID and a writable descriptor to a
private copied file or promotion candidate can still race a final digest
check. A future complete-input profile needs source-pinned dependency
discovery that rejects unresolved external/generated includes before
validation.

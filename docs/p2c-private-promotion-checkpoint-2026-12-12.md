# P2-C private promotion checkpoint

The existing `--source-tree-integrity` opt-in supports only unprepared generated
SystemVerilog from a selected in-tree, regular-file source root. On that path,
the public builder now moves the checked staged wrapper to a second private
temporary directory before its last source and candidate checks. The validator
only receives the original staging path. Promotion uses the moved inode, so a
later replacement at the validator-known path cannot change the promoted bytes.
The omitted flag retains the existing promotion path and output bytes.

The focused public-route test changes the privately staged candidate during
the final source-tree check. The final candidate check rejects it and leaves
the known-good output intact. The unchanged opt-in control promotes exact
candidate bytes; the omitted control preserves legacy behavior. The source-tree
and candidate-integrity modules passed 8 tests and 22 subtests, with syntax
and diff checks clean. No HDL tool or simulator ran.

This does not make verification and replacement atomic against a process with
the same user ID that discovers the private path or holds an open writable
descriptor to the inode. It also does not establish completeness for generated
or out-of-tree includes. The next production slice is a source-pinned input
closure that copies every consumed dependency into a private build root before
preprocessing, with a failing adversarial nested-header mutation case.

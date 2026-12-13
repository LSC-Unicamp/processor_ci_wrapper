# P2-C pinned-input final-symlink guard

Foundation `f01215f`. `selected_input_hashes` already rejects a symlink in
an explicit `include_files` path when it takes the snapshot. Before this
change, `assert_input_hashes` used `Path.is_file()` and `read_bytes()` at
promotion time. Both followed a final symlink, so replacing a pinned header
with a link to identical bytes could pass the digest comparison.

`assert_input_hashes` now opens each existing pinned path with `O_NOFOLLOW`
and hashes only an open regular-file descriptor. A missing path still matches
a pinned absence; any present path fails that absence comparison. An open
error, nonregular file, digest drift, or final symlink keeps the existing
`Canonical preparation input changed` error contract. The descriptor keeps
the bytes being hashed tied to one opened file during that check.

The public-route regression snapshots an explicit Verilog header, then its
mocked validator replaces that header with a relative symlink to a sibling
file containing the exact original bytes. Promotion is rejected and the
known-good wrapper remains byte-identical. The existing explicit-header
drift/control and pre-staging rejection tests continue to pass.

```text
python -m pytest -q tests/test_p2c_include_closure_boundary.py
3 passed, 19 subtests passed
```

This high-risk promotion-integrity increment used a focused pure regression,
Python syntax and diff checks. It did not run an HDL tool or simulator. It
does not establish general consumed-include closure, protect parent-directory
replacement, or eliminate the final check-to-replace race under a same-user
writer. P2-C remains Open.

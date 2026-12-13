# P2-A selected SV source byte pins

Foundation `f01215f`. The opt-in `observe_sv_top` result now appends a
backward-compatible `source_hashes` field. Each successful observation carries
ordered `(canonical path, SHA-256)` pairs for its selected SystemVerilog
sources. The reader requires regular selected files with no final symlink,
hashes their bytes before invoking Verilator and checks the same path and
hash after the tool returns. Missing, nonregular, replaced or changed
selected files cannot yield `ok`. Existing positional `PortEvidence`
construction and status names are preserved.

The focused mutation control changed a selected source after the real
Verilator subprocess returned and before the parser accepted its JSON. The
result was `error` with the tool argv retained. The exact-source control
returned the canonical path and expected digest.

Validation:

```text
python -m pytest -q tests/test_verilator_port_evidence.py
7 passed, 3 subtests passed
python -m py_compile core/verilator_port_evidence.py tests/test_verilator_port_evidence.py
exit 0
git diff --check
exit 0
```

This is a before/after selected-file byte check. It does not establish
atomic identity at every Verilator read, consumed include closure, or general
role inference. P2-A remains Open.

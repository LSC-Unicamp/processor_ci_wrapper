# P2-C typed SV direct one-file input boundary

Risk: **high** because this is a public opt-in generation route. The bounded
validation budget was one focused rejection and one existing unchanged control
with real Verilator observation/lint, plus syntax and diff checks. No simulator
or model call ran for this increment.

The public `typed_sv_direct` Wishbone Single route requires one pinned SV
source. It now rejects any `` `include`` directive in those selected bytes
before port observation, staging, or candidate promotion. A source with an
unlisted header can otherwise change its effective parsed interface while
retaining the pinned top-file SHA. The no-include boundary is intentionally
strict, including an inactive directive or comment containing that token;
include-bearing configurations must use a separately qualified route. The
existing source SHA, explicit plan, config and candidate rechecks are retained.

The focused negative used a correctly re-pinned top source containing an
untracked include and checked that no Verilator observation began and a
preexisting known-good wrapper remained byte-identical. The unchanged
single-file control still observed, rendered, linted and promoted. Command:

```text
python -m pytest -q tests/test_p2b_public_typed_sv_direct.py -k 'include_before_observation or observes_renders_lints_and_promotes'
2 passed, 3 deselected
```

This establishes a complete source-byte boundary only for the one-file,
no-include typed direct profile. It does not validate bus runtime, repeat
generation/validation, external tool defaults, other source sets, or P2-C
closure. The frozen checklist is unchanged.

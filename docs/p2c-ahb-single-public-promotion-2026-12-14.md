# AHB-Lite Single validated public promotion checkpoint

Foundation: Wrapper `100e2d7`, before the coordinating selected-validator
hook review. This high-risk focused checkpoint calls the real public
`main.build_wrapper(..., selected_adapter_validate=True)` route with no
source-preprocessor, selected-top observer, generic validator or family
validator mocks. The selected one-file core is an immutable
response-checking fixture, and the exact named AHB-Lite Single capability is
authored in the config. Each selected source is observed by the HDL tool,
processed by the normal source path, rendered with the real Processor and
adapter receipts, and compiled/run against the independent delayed-ACK sink
through the staged family validator before promotion.

| Selection | Config SHA-256 | Two promoted wrapper SHA-256 values | Selected verdict |
| --- | --- | --- | --- |
| SV | `4463da40fd26ba77087afda64b307c3c5e49bb26c0553784491dcfdf87c841c2` | both `878c866806589e6657a141f86b1266c152d1855bc588f6cc3aab86143932f77d` | `AHB_PUBLIC_SV_SINGLE_PASS samples=3 ack=1 completed=1` |
| VHDL | `0669ab5b3af1a8b391ba6be1f7740de9a85cfa62f7e14dc5c566705c74a2979f` | both `4e8096e9ce305bd28d20be3eb7307ec381eb3433c536cd42483dfad4d2350546` | `AHB_PUBLIC_VHDL_SINGLE_PASS samples=3 ack=1` |

The selected core bytes before the negative mutation matched the source
pins in `core/ahb_single_staged_validation.py`: SV
`ec6fb8957282c5b27a42a0827173398f6043ef32861833e2deb3467090b29d33`
and VHDL
`5e4ec8234edb1cd2eb46644ed509bbcaf209705847b30672766acc70e8a83c3f`.
For each language, two serial public jobs used separate
output roots, began with existing known-good wrapper bytes, and promoted only
the byte-identical validated candidate above. The validator itself requires
the exact marker once after zero-exit compile and run and rechecks all input
pins. A later one-byte selected-source append made the family validator
reject before compilation, left the first promoted wrapper byte-identical,
and removed private staging. Output directories contained only the final
wrapper. This is a failure-preservation check of source identity, not a new
AHB protocol negative.

Focused command and resource summary:

```text
/usr/bin/time -f 'outer_wall_s=%e outer_peak_rss_kib=%M' python -m pytest -q tests/test_p2c_ahb_single_public_promotion.py --basetemp=/tmp/wrapper-p2c-ahb-public-20261214
2 passed in 11.42s
outer_wall_s=11.62 outer_peak_rss_kib=399512
```

Both test cases enforce 12 GiB MemAvailable and 4 GiB free `/tmp` before
launching tools. Detailed compile/run argv, GNU Time and scratch records are
retained by the direct validator test in
`p2c-ahb-single-validated-2026-12-14.md`; this public route's validation
directory is deliberately private and transient, so its per-job logs are
removed on promotion. No full suite was run. The focused Python syntax and
diff checks passed.

This certifies one pinned SV and one pinned VHDL AHB NONSEQ SINGLE read with
delayed ACK as a P2-C public promotion checkpoint. It does not qualify
other source programs, AHB transfer classes, writes, errors, resets,
general bus behavior or Phase 4, and it does not alter the frozen checklist
or ledger. The coordinating supervisor must review it on the integrated
selected-validator hook before any gate-status change.

# Pinned PicoRV32 staged typed generation repeat

Foundation: accepted Wrapper `d5565c2`. This opt-in
[focused test](../tests/test_p2c_pico_staged_repeat.py) reused the existing
real PicoRV32 `typed_sv_direct` selection from
`tests/test_p2b_public_typed_sv_direct.py`: one 94,657-byte source,
`picorv32_wb`, Wishbone Single, 25 explicit parameters, ten direct
bindings and explicit actions for the other 14 endpoints. It ran the
public `build_wrapper(..., typed_sv_direct_validate=True)` route twice,
serially, in separate private job roots. Job 2 started only after Job 1
had passed. The source file was copied from the pinned local RV-Bench
checkout for each job; canonical checkout and copied source hashes matched.

Both jobs reported the same SHA-256 values:

| Input or output | SHA-256 |
| --- | --- |
| Selected `picorv32.v` | `0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622` |
| Exact config bytes | `2f39cae105d644105bb9940363bf0a7fd65526c74e88fbbd03cf63ecbae20518` |
| Canonical `ConnectionPlan` | `052f65d4e402fd49268a612dc5c2227a8c02f0202b73c6b70e60d63b66da16a5` |
| Promoted wrapper | `ca6e1c13c2d981184f3708aaa09d7ccac533aec52c53c8b2621a212da86942b7` |

Each job made five zero-exit subprocess calls: two Verilator JSON top
observations, one generated-wrapper lint, one validator compile and one
validator run. The exact argv, cwd, return codes and output hashes are in
the [raw receipt](p2c-pico-staged-repeat-2026-12-14.json), SHA-256
`f40ac11ea28cb6baaa09f0de8182bbcb25e81f78fd2ee2962b5be9b24e7a6d7b`.
After replacing only private job and temporary observer names, all five
argv/cwd/exit triples matched between jobs. The raw JSON-observation
stdout hashes differ because their private paths differ. Both promoted
candidates had the same bytes, and copied source/config bytes remained
unchanged after validation. The verifier returned identical
`pass/runtime/signature_found=true/smoke_only=true` verdicts with ordered
trace and end marker. This is signature smoke, not an independent bus or
ISA result.

Preflight found 14,526,996,480/14,528,069,632 bytes MemAvailable and
7,216,295,936/7,215,833,088 bytes free in `/tmp` before jobs 1/2,
above the 12 GiB/4 GiB thresholds. The focused invocation used
`MAKEFLAGS=-j1`, a 150-second outer cap, and the production validator's
bounded subprocess calls. Job elapsed times were 5.642 and 5.686 seconds;
outer elapsed was 11.74 seconds and peak process RSS was 347,404 KiB.
Sampled peak scratch was 1,805,752 bytes in each separate root; retained
bytes after private staging cleanup were 100,638 per root. The focused
pytest passed 1/1 in 11.50 seconds; test syntax and diff checks passed.

Execution source pins: `main.py`
`c55f46da5581c02d4060347c50805acad6afc40f254d80b5dbcfe03067f5ebee`,
`core/checked_sv_instance.py`
`e9b3c091fb0960887eb8431709e361b2489b22cc356eefff3b080db5c56c34ea`,
`core/interface_plan.py`
`1f3289bc3ce89acd002e0a139a16b6f166b1ba127e4577f201c3e2ccc3505182`,
`core/hdl_process.py`
`475dfaac3201f10cfbff9021fab30137bed85f563101e875bea5735d1aee8ae8`,
`templates/wrapper_sv.j2`
`dcec084933aec5fc3702c62f8e3cc2d21930a48ba5c4404b00bbb1751762a64e`,
`internal/memory.hex`
`5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec`,
and `/usr/bin/verilator`
`d74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9`.

This extends the P2-C reproducibility evidence from a synthetic known-good
fixture to one pinned real PicoRV32 source and typed selection. The existing
finite P2-C closure remains scoped; other public generation routes,
include-bearing sources, protocol timing and parent Phase 2 qualification
remain outside this receipt. The frozen checklist and ledger are unchanged.

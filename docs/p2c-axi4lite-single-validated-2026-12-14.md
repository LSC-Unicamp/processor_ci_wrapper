# P2-C named AXI4-Lite Single staged SV validator checkpoint

Foundation: Wrapper `7f219aa`. Risk: high, because a public generated
wrapper can compile while its Processor feedback or independent sink response
is wrong. This slice adds a production-owned, source-pinned staged validator
for one selected SV core-only fixture. It is intended to be called by the
public staging route before promotion; this branch does not edit `main.py`.

The validator requires exactly one selected source with SHA-256
`91b93fdb5018f2a8f49e4f115bce17e554ff4b62d5620e941f1be66959434368`,
the staged candidate SHA-256
`7b8afa4492c5d8009864ef557e079b3a78b57baa1e3f1133e621fa4b6c0fec7c`,
its independent bench SHA-256
`2f0c59e2a0e80468b82c6414b95375b2fb29adcc3bec8ffab8018235a69a6bf9`,
adapter SHA-256
`0299553c5a0c6541094b4519e1a7b06b793638bf9e5af0c03500a74080a07238`,
and `/usr/bin/verilator` SHA-256
`d74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9`.
It checks every pin again after the run. The fixed bench is a byte-for-byte
copy of the earlier selected generated-wrapper read-after-write sink fixture,
now owned by production code rather than imported from a test. Its rising
edge monitor checks AXI channel handshakes, two qualified Wishbone requests,
four stable sink samples per delayed ACK, response ordering, held B/R, final
read data and absence of bounded duplicates.

One focused helper invocation generated the selected candidate using the
existing public renderer and selected binding receipts, then compiled the
actual candidate against the pinned source and adapter:

```text
python -m pytest -q tests/test_p2c_axi4lite_single_validated.py::test_selected_staged_candidate_executes_write_then_read --basetemp=/tmp/p2c-axi4lite-single-helper
1 passed in 5.34s
```

The exact compile argv, stdout/stderr, run argv and time records are retained
under `/tmp/p2c-axi4lite-single-helper/test_selected_staged_candidate0/validation`.
Verilator used `--binary --timing --Wno-fatal -j 1 -DSIMULATION --top-module tb`
with a separate `--Mdir`; it completed in 5.22 s at 397,932 KiB peak process
RSS. The short run completed in 0.00 s at 4,376 KiB peak RSS. The temporary
test root contained 908,731 bytes. Before launch, `MemAvailable` was
13,299,600 KiB and `/tmp` had 6,180,163,584 free bytes. The marker was:

```text
PUBLIC_SV_OPTIN_READ_AFTER_WRITE_PASS aw=2 w=8 write_wb=9 write_ack=12 b=13 b_consume=23 ar=24 read_wb=25 read_ack=28 r=29 r_consume=38 held_b=10 held_r=9
```

A separate pure control passed: a changed candidate rejects before building,
the known-good sentinel stays unchanged, and `is_vhdl=True` rejects before
building. The helper requires an isolated new validation directory and
returns exact argv, verdict, time/RSS and scratch accounting to its caller.
Syntax and diff checks passed.

**This is one SV helper result, not yet a P2-C public promotion.** Public
staging still needs to call it before `os.replace`, with two identical
positive public jobs and a known-good-preserving rejected verdict. VHDL
Single requires its own pinned response-aware bench and is explicitly
unsupported by this helper. Other cores, error responses, masks, reset,
AXI4 bursts and Phase 4 protocol qualification are outside this finite result.

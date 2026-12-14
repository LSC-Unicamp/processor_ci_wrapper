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
Single required its own pinned response-aware bench at this initial commit.
Other cores, error responses, masks, reset,
AXI4 bursts and Phase 4 protocol qualification are outside this finite result.

## VHDL Single follow-up

The same API now accepts `is_vhdl=True` only for a separate exact one-file
VHDL source SHA-256
`ed03a1648d6c9c0d70f5c1da669553cad6fcfe8655628a813debfdf511df6152`,
candidate SHA-256
`68490bd1f3ad7b4a547b5799a88a18ddd5b354d3b444a165359cf409f611d193`,
production-owned bench SHA-256
`e0e63e2c1e8ca50f536740affc09a8b1f3f4bb5bcc9055f9d321b48985e9675d`,
adapter SHA-256
`e78076a481522858fe9cb8524c9b986d5eb802754333dee0cf6c713512e99c69`,
and GHDL SHA-256
`6e1c1ea01a4bb1238e146d81d1f45432e04e4bd265a495f95abab17143fe179d`.
The bench is a byte-for-byte copy of the accepted generated VHDL active
read-after-write fixture. The selected source, candidate and pins are
rechecked after execution; the helper requires both its independent sink
and Processor handshake verdicts exactly once.

One focused helper command passed on a named generated VHDL candidate:

```text
python -m pytest -q tests/test_p2c_axi4lite_single_validated.py::test_selected_vhdl_staged_candidate_executes_write_then_read --basetemp=/tmp/p2c-axi4lite-single-vhdl-helper
1 passed in 0.16s
```

GHDL analysis, elaboration and run used one separate work root and completed
at 0.00/0.01/0.03 s with peak process RSS 7,752/8,788/11,912 KiB. The
temporary test root used 12,698 bytes. Preflight had 14,323,632 KiB
`MemAvailable` and 6,175,739,904 free bytes under `/tmp`. Exact argv,
stdout/stderr and GNU Time records are retained under
`/tmp/p2c-axi4lite-single-vhdl-helper/test_selected_vhdl_staged_cand0/validation`.
At 235 ns the Processor reported one AW, W, B, AR and R acceptance; at
280 ns the independent sink reported `GENERATED_VHDL_ACTIVE_PASS requests=2
acks=2`. Two pure controls passed: VHDL candidate drift refused before
building, and an invalid language selector refused before building. Python
syntax and staged diff checks passed.

The VHDL follow-up is a **direct helper result**. Public staging integration,
two repeatable positive public promotions and failure preservation remain
required before this selected route can satisfy P2-C. The selected 32-bit
serial okay profile does not establish AXI4 bursts, other cores, error
responses or broad protocol qualification.

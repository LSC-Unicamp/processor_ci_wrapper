# P2-B public typed SV direct runtime checkpoint

Risk: high, because generated bus bindings can compile while wiring requests or
responses incorrectly. The validation budget was one resource-gated Verilator
`-j 1` compile and one short run of the existing opt-in public typed direct
route. No production edit or broad suite was needed.

The focused test extends `test_p2b_public_typed_sv_direct.py`. It generates the
standard wrapper through `build_wrapper(typed_sv_direct=...)` from one pinned
synthetic Wishbone Single SV core. An independent sink checks `core_cyc/stb`,
read direction, mask, address and write data on two held request samples before
returning one ACK with `0x1234ABCD`. The core captures that data, drops its
request, and retains the captured word after the sink changes its response
data. The bounded post-completion window checks for a duplicate request.

The source SHA-256 was
`dcf2134eaee31a4a5debf3168e0d3b91ecb808dc2246aaf6629eb7dff8f9eee2`;
the generated wrapper SHA-256 was
`4a2f115a3d1fec05c370c1de4926d1d287238907b719b2e71744ef95e8e72043`.
The preflight required at least 12 GiB `MemAvailable` and 4 GiB free `/tmp`.
One focused command passed:

```text
python -m pytest -q -s tests/test_p2b_public_typed_sv_direct.py::test_public_typed_direct_delayed_ack_runtime
1 passed in 5.12s
P2B_TYPED_SV_RUNTIME_PASS requests=1 acks=1 held=2 captured=1234abcd
```

The test invokes Verilator `--binary --timing -j 1 --top-module tb --Wno-fatal
-DSIMULATION` in a separate temporary build root. Peak compile/run process RSS
was 401,364/4,036 KiB; scratch files totalled 831,391 bytes. Python syntax and
`git diff --check` passed. There was no failed HDL attempt.

Against the frozen P2-B criteria, this supports one exact checked ten-signal
direct map and one executable generated Wishbone Single read/ACK binding. It
does not establish general required/null/default policy, nonidentity
transformations, AXI/AHB/custom adapters, VHDL parity, wider bus behavior or
production selection. P2-B remains Open.

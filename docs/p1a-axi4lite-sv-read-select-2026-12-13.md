# P1-A AXI4-Lite SV read select after a partial write

The selected `DECOUPLED_WRITE_OPT_IN=1` SystemVerilog adapter captured
`WSTRB` for a write but did not assign `wb_sel_o` on the following read.
After a write with `WSTRB=0xB`, a Wishbone sink that honors read byte selects
would see the retained `0xB` instead of the full 32-bit read mask. The legacy
adapter branch is unchanged. The selected branch now sets `wb_sel_o` to all
ones on the accepted AR launch and holds it with the other Wishbone request
fields until ACK.

I extended the existing independent-sink write–read–write fixture so its
second request requires `wb_sel_o=0xF` after the first write's `WSTRB=0xB`.
The one focused Verilator 5.054 build/run passed with three exact Wishbone
requests and delayed ACKs, AXI counts AW=2, W=2, AR=1, B=2, R=1, and stable
Wishbone fields through each ACK. The final marker was:

```text
MIXED_ARRIVAL_PASS requests=3 acks=3 aw=2 w=2 ar=1 b=2 r=1 read=A1B2C3D4
```

The focused command was `python3 -m pytest -q -s
tests/test_p4a_axi4lite_sv_mixed_arrival.py::test_sv_axi4lite_optin_mixed_arrival`
(one test passed in 5.12 s). Its Verilator compile used `--binary --timing
-j 1 --top-module tb --Wno-fatal` with the fixture bench and selected adapter
source. Compile/run took 5.093/0.002 s, peak compile process RSS was 398,260
KiB, and scratch files occupied 997,618 bytes before cleanup. Launch checks
found 20,054,416 KiB `MemAvailable` and 14,964,731,904 free `/tmp` bytes.
The full captured command/output log is at
`/tmp/p1a-axi4lite-sv-read-select-1213.log` (SHA-256
`d0fb4d792b47c733a4a01661185d24cc22fd596eea4fe04dbab12bcf23966bb7`).
The edited adapter and test SHA-256 values are respectively
`0299553c5a0c6541094b4519e1a7b06b793638bf9e5af0c03500a74080a07238`
and `9429e76ef12a11a9f056bdb4c49d1e128cf839cc09f7c19799fc185563a3ce0c`.
Python syntax and diff checks passed.

This checks one selected 32-bit direct adapter profile, not every generated
wrapper route or full AXI4-Lite behavior. The VHDL selected adapter has the
same source-level read-select omission and needs its own correction/evidence.
The changed SV source invalidates current-source hash pins in other tests and
the bundled-sink guard; those require separate serial requalification before
the foundation integrates this commit. Historical receipt hashes remain
historical. P1-A and P4-A stay Open; the frozen checklist and ledger are
unchanged here.

# P1-A selected VHDL AXI4-Lite read select after a partial write

The `DECOUPLED_WRITE_OPT_IN=true` VHDL adapter captured `WSTRB` for a write,
then launched a read without assigning `wb_sel_o`. A Wishbone responder using
read byte selects would receive the prior write mask. The selected read launch
now sets every `wb_sel_o` bit to one. The default legacy generate branch is
unchanged.

I extended the existing independent-sink write–read–write fixture. Its first
write uses `WSTRB=0xB`, and the following 32-bit read now requires `SEL=0xF`
at Wishbone launch. The sink also checks that address, direction, data and
select remain stable until its delayed ACK. The focused command was
`python -m pytest -q -s tests/test_p4a_axi4lite_vhdl_mixed_arrival.py::test_vhdl_axi4lite_optin_mixed_arrival`.
One GHDL analysis, elaboration and run passed, finishing at 311 ns with
three Wishbone requests and ACKs, AW=2, W=2, AR=1, B=2 and R=1. The marker was:

```text
VHDL_MIXED_ARRIVAL_PASS requests=3 acks=3 aw=2 w=2 ar=1 b=2 r=1 read=A1B2C3D4
```

The launch gates found 20,216,976 KiB `MemAvailable` and 14,908,203,008
free `/tmp` bytes. Peak process RSS was 12,400 KiB and scratch files occupied
10,607 bytes. The full captured log is
`/tmp/p1a-vhdl-read-sel-1213.log` (SHA-256
`957395daadeca1f7a7f3acee1d886a3a9e4876a89e791c9feada9bce5ca91a95`).
The VHDL source SHA-256 changed from
`5bc44e0de92a13abe76556ef1df5cb3be43ea0835abec34ffb092f7a025c440b`
to `e78076a481522858fe9cb8524c9b986d5eb802754333dee0cf6c713512e99c69`.
Python syntax and diff checks passed.

This is one selected 32-bit direct-adapter result. It does not qualify a
public generated-wrapper route or every AXI4-Lite transaction. Nineteen other
current-source test pins still name the previous adapter SHA and require a
separate mechanical requalification; historical receipts retain their pinned
hashes. P1-A and P4-A remain Open under the frozen criteria.

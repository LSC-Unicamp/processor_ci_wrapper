# Current Vex Dual data endpoint reset check

The historical direct endpoint reset run used endpoint SHA-256 `4da36f1…`.
The selected public Vex Dual wrapper now uses endpoint SHA-256
`345f98d301fe16a8d707d7fca381258060244fe7b037fc0f731da0568d11d5f5`,
so the old run was not transferred to the current source. The current
generated candidate SHA-256
`af1499bc47f9de177a48ba4a9c47745db7d82923ae5cee4152602a5838547a22`
instantiates that endpoint as `data_endpoint` with `READ_ONLY=0`,
`clk_core`, `rst_core`, `data_mem_sink_quiesced_i` and `data_mem_ack` connected
to the matching ports. The candidate's `rst_core = ~rst_n` and the selected
source's active-high reset input establish the polarity at that boundary.

The existing direct [endpoint test](../tests/test_p2a_vexriscv_wb_word30_endpoint.py)
was rerun once against the **current** endpoint bytes. Its checked RW reset
sequence launches a request, asserts reset before the sink ACK, observes no
downstream CYC or CPU ACK/ERR, supplies an old ACK while the sink is not
quiescent, and then completes a distinct new request only after drain.
The test also checks held data/SEL and separate read-only behavior.
Preflight verified the current endpoint hash and selected data-instance
connections, with 14,615,412 KiB MemAvailable and 5,211,963,392 bytes free
under `/tmp`. The bounded command passed on the first attempt:

```text
python3 -m pytest -q -s tests/test_p2a_vexriscv_wb_word30_endpoint.py \
  --basetemp=/tmp/p4b-vex-current-data-endpoint-reset
1 passed in 5.38s
VEX_WB_WORD30_PASS ro_req=5 ro_ack=4 ro_err=2 rw_req=2 rw_ack=1 rw_err=2
```

The test's generated SV bench was 7,849 bytes, SHA-256
`2daee5fd6b844833f58ba986333bbda38b958d483cfecb603785f9b6a61c5b07`.
This is current-source data-endpoint component evidence tied to the exact
selected wrapper's instance wiring. The separate [selected full-core
instruction reset run](p4b-vex-selected-reset-traffic-2026-12-14.md)
shows CPU restart on the instruction side. This direct test does **not**
claim that the real Vex CPU resumes a data transaction after reset; that
behavior and other machine settings require their own evidence if declared
supported. No RTL, public route, frozen checklist or P2 certificate changed.

# Post-RVFI logger-edge control

The first drain receipt preserved in `p1c-act-I-sw-00-fixed2-drain-first-receipt-2026-12-13.md`
stopped on the RVFI pulse at a rising edge. The passive `RETMEM` logger in
`scripts/p0_cv32e40s_passive_rvfi.py` emits at the following falling edge.
The private C++ control now latches the exact RVFI pulse cycle and returns
only after `cycle > tohost_retired_cycle`. The old 64-half-cycle timeout from
accepted terminal DATA ACK is retained.

The source-pinned observed top remains
`36c114a784dd4a136295b0563128dd9beb9c25a9b9732b02768f4eb2520d172e`.
The private C++ transform is pinned from
`05121b6fa05a1f4d67f8e885019db4885db96c06675a01f77689d830a3c3c830`
to `f4c34c187027924416f91a0995473d2733e336a1996fd299a7782d2418f76d5b`.
The focused source control checks the accepted DATA ACK arm, RVFI latch,
one additional half cycle, finite timeout and mutation rejection. The next
real run must still reconcile every accepted DATA write with a logged RVFI
store and reject extra writes; no previous receipt is rewritten.

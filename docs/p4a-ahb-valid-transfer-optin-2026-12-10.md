# P4-A bounded valid-transfer opt-in — 2026-12-10

The accepted IDLE/HWRITE-high defect observation at `c057314` / `a8ea1f3` remains in [the static write-data report](p4a-ahb-write-data-phase-2026-12-10.md). Its old adapter SHA-256 is `610ddf680b005194dfaf9da12ee95e456ae2ed94695eeaffef2524164581bcb1`. This correction changes `internal/ahblite_to_wishbone.sv` to SHA-256 `3b06301c777b5a22bb6664c5286995380807b584b5c475b6c0ea5a684560fe9d`.

## Exact scope

The new generic adapter parameter `REQUIRE_VALID_HTRANS` defaults to `0`. At `0`, the request-start condition remains `(HTRANS[1] || HWRITE) && HREADY`, preserving the prior IDLE/HWRITE-high behavior. At `1`, the start condition is `HTRANS[1] && HREADY`, so only NONSEQ and SEQ can start a request. `HOLD_SINGLE_REQUEST` is independent and unchanged; the bounded supported candidate enables both parameters. No burst, wider AHB, ISA, production selection, P4-A closure, or CFG-02 closure is inferred.

The focused write-data bench uses two instances receiving identical AHB inputs and separate Wishbone sinks: one with `HOLD_SINGLE_REQUEST=1` and the new parameter at its default, and one with both options enabled. In each instance, the sink counts and records requests using only Wishbone pins. The NONSEQ SINGLE write run supplies an address-edge sentinel `0x11223344`, then a distinct data-phase payload `0xd3a5c719`; each sink accepts exactly once at edge 2 with the latter payload. The IDLE/HWRITE-high run confirms the default instance presents requests after edges 1 and 3, gets one sink ACK at edge 2, and raises `HREADYOUT` on completion. The enabled instance presents no Wishbone request or ACK, gets no sink acceptance or completion, and remains AHB ready.

The stalled-slave bench pins the new source and enables both options. It presents only valid NONSEQ acceptance, then IDLE with `HREADY=0` while waiting, so the new start filter does not change its intended behavior. Its read, write, and no-ACK cases retain the existing held-request, one-grant, and bounded-no-completion classifications.

## Verification

`python -m py_compile tests/test_p4a_ahb_write_data_phase.py tests/test_p4a_ahb_stalled_slave.py` passed. `python -m pytest -q tests/test_p4a_ahb_write_data_phase.py tests/test_p4a_ahb_stalled_slave.py` passed: two Verilator compiles and five short simulation runs (two write-data/IDLE, three stalled-slave). `git diff --check` passed. Only the adapter, these two tests, and this note were changed; they are left uncommitted for serial supervisor review.

# Public typed PicoRV32 data-program runtime checkpoint

This bounded check exercised the public `typed_sv_direct` route for one pinned PicoRV32 Wishbone Single wrapper. Before the run, the interrupted worktree had only an uncommitted test; no data-program compile or run artifacts existed. The reviewed eight-word RV32I program and six-event data plan from `tests/test_p1b_picorv32_native_single.py` were copied into an independent Wishbone sink. The sink held every request stable for two samples, returned the selected backing word with one delayed ACK, and tracked instruction fetches separately from data transactions.

The focused command was:

```text
RUN_P2B_PICO_DATA=1 python -m pytest -q -s tests/test_p2b_public_typed_sv_direct.py::test_public_typed_pico_response_aware_data_program --basetemp=/tmp/wrapper-p2b-data-run
```

It passed, `1 passed in 5.62s`, on the first and only data-program HDL attempt. The bench checked ordered data requests: read `0x100` returning 5, write `0x104` with 5, read `0x104` returning 5, write `0x3c` with 5, write `0xfc` with 5, and read `0xfc` returning 5. It also checked the eight ordered instruction fetches through the loop instruction, full write strobes, stable held request fields, no withdrawal before ACK, and final backing words at `0x104`, `0x3c`, and `0xfc`. The run printed `P2B_PICO_TYPED_DATA_PASS`; there was no HDL mismatch.

Pinned SHA-256 values: source `0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622`; config `2f39cae105d644105bb9940363bf0a7fd65526c74e88fbbd03cf63ecbae20518`; canonical plan `052f65d4e402fd49268a612dc5c2227a8c02f0202b73c6b70e60d63b66da16a5`; generated wrapper `ca6e1c13c2d981184f3708aaa09d7ccac533aec52c53c8b2621a212da86942b7`; data-program bench `b08ecc02165d52e93939d2dee5d92334a7b6b914dcea6cff8f86ea4e020e3cbb`. The test rechecked source, config, plan and wrapper bytes after execution. Verilator was version 5.054.

The exact compile argv was:

```text
/usr/bin/time -v -o /tmp/wrapper-p2b-data-run/test_public_typed_pico_respons0/compile.time /usr/bin/verilator --binary --timing -j 1 --top-module tb -Wno-fatal -DSIMULATION --Mdir /tmp/wrapper-p2b-data-run/test_public_typed_pico_respons0/obj /tmp/wrapper-p2b-data-run/test_public_typed_pico_respons0/tb.sv /tmp/wrapper-p2b-data-run/test_public_typed_pico_respons0/source/picorv32.v /tmp/wrapper-p2b-data-run/test_public_typed_pico_respons0/output/pico.sv
```

The exact run argv was:

```text
/usr/bin/time -v -o /tmp/wrapper-p2b-data-run/test_public_typed_pico_respons0/run.time /tmp/wrapper-p2b-data-run/test_public_typed_pico_respons0/obj/Vtb
```

Both exited zero. GNU Time measured 5.28 seconds and 398,428 KiB peak process RSS for compile, and less than 0.01 seconds and 4,056 KiB for the run. Retained scratch files totalled 1,218,479 bytes. Preflight required at least 12 GiB `MemAvailable` and 4 GiB free `/tmp`. Python syntax and `git diff --check` passed.

This qualifies the pinned generated wrapper's observed instruction and response-aware data program path only. It does not establish general optional-port electrical safety, other parameter variants, VHDL parity, or adapter behavior. P2-B remains Open under the frozen checklist; no checklist or ledger entry was added.

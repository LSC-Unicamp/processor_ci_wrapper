# Public SV core AXI4-Lite opt-in requalification on final Wrapper tip

This bounded check starts from clean Wrapper foundation `1db9d9d`. Its recent production changes extended SV dual AXI4-Lite selection and added an unrelated T02x VHDL opt-in; the public SV **single-core** fixtures still needed executable requalification on the resulting `main.py` and `core/make_wrapper.py` bytes. Only those two exact SHA-256 pins changed in each of the three existing tests. Their stimulus, expected event counts, default-instance digest, feedback assertions, and selected adapter source stayed unchanged.

| Pinned file | SHA-256 |
| --- | --- |
| `main.py` | `2160643b2e105e878f3c70162b3e9f3933e9d4c5c21ef819708909e9c1b32b77` |
| `core/make_wrapper.py` | `7740a203d23383675c6f0a95dc23d8459394c4d141696890b3833dded1812d6c` |
| `core/bus_defines.py` | `e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5` |
| `templates/wrapper_sv.j2` | `4313cbbd271491b618e3a62e37f9976835ed99ea4142c192a2475ea49548f9c3` |
| `internal/axi4lite_to_wishbone.sv` | `b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a` |

Nine pure checks passed with the three executable cases deselected. After the other SV worker released the shared slot, the three executable cases each ran once, serially, in distinct `/tmp` roots. Each test required at least 12 GiB `MemAvailable` and 4 GiB free `/tmp`, invoked Verilator with `-j 1`, used a 90-second compile cap and bounded short simulation, and recorded exact argv in its terminal log.

| Focused pytest case | Launch MemAvailable / `/tmp` free | Result and selected events | Compile peak RSS / scratch |
| --- | --- | --- | --- |
| `tests/test_p4a_axi4lite_public_sv_core_optin_runtime.py::test_public_generated_sv_core_optin_runtime` | 24,206,780 KiB / 16,022,642,688 B | Passed in 5.35 s; AW 2, W 8, WB 9, ACK 13, B 14, B consume 22 | 398,572 KiB / 865,150 B |
| `tests/test_p4a_axi4lite_public_sv_core_optin_read_after_write.py::test_public_generated_sv_core_optin_read_after_write` | 24,188,852 KiB / 16,022,630,400 B | Passed in 5.36 s; AW 2, W 8, write WB/ACK 9/12, B 13, AR 24, read WB/ACK 25/28, R 29 | 401,084 KiB / 904,898 B |
| `tests/test_p4a_axi4lite_public_sv_core_optin_read_first.py::test_public_generated_sv_core_optin_read_first` | 24,260,304 KiB / 16,022,622,208 B | Passed in 5.33 s; AR 2, read WB/ACK 3/6, R 7, AW 21, W 26, write WB/ACK 27/30, B 31 | 399,012 KiB / 910,854 B |

The invocations were `python -m pytest -q -s <case>` for each exact case in the table. Their transient terminal logs had SHA-256 values `58742199668a3f000f3887fac573486f8c3c584d5cd84eec423ca5bbf7df9e1f`, `e3177264831394137257d0dbb97f21b9784c0cb16228458e31fe58e8ea9f6cd7`, and `ea44f3c0f56d3f2bbda5fdb934c283272aba2cc19483a8d5fc153566f9da7d49` in table order. The logs were left outside the repository; the measurements and selected event lines above are preserved here. Syntax and staged diff checks passed.

This verifies the selected public SV single-core opt-in fixture behavior at the exact final source pins. It does not establish SV dual or VHDL behavior, general AXI4-Lite fairness or masks/errors/reset, production selection for other cores, or P2-B/P4-A closure.

# P4-A generated-wrapper pin requalification, 2026-12-12

This bounded run starts from accepted Wrapper foundation `9c4ad01e2dc1c4e5d63ce55a372e32c8ba97111a`. Only source SHA-256 pins in four previously accepted generated-wrapper tests changed. Their fixtures, benches, assertions, source strings, and HDL commands are unchanged. Historical failed attempts remain in their original reports.

Direct hashes of current source:

| Source | SHA-256 | Pin update |
| --- | --- | --- |
| `main.py` | `80059df99177de37dd865ebc52c6c51a1104765039ed4e4843694ac9407c2975` | All four tests |
| `core/make_wrapper.py` | `d2edf981cae52aa1c849aaaa160f1593e0c4f0e8fd61153015f54b6924d9962b` | All four tests |
| `core/bus_defines.py` | `e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5` | SV core and VHDL core tests |

All other pins in the four tests matched their directly hashed sources. Preflight measured `MemAvailable=25,376,220 KiB` (at least 12 GiB required) and `/tmp` free `16,153,075,712 bytes` (at least 4 GiB required). Each focused file was invoked exactly once, serially, with a separate pytest `--basetemp`. The tests also create separate `/tmp/p4a-generated-*` HDL scratch roots and delete them on exit.

| Focused test file | Isolated pytest root | Result | HDL compile or analysis peak RSS | HDL scratch at metric capture |
| --- | --- | --- | ---: | ---: |
| `tests/test_p4a_axi4lite_generated_sv_core_smoke.py` | `/tmp/p4a-requal-pytest-sv-core` | Collection error, exit 2: `ModuleNotFoundError: No module named 'main'` from the `pytest` entry point | N/A: HDL not started | N/A: HDL scratch not created |
| `tests/test_p4a_axi4lite_generated_sv_dual_smoke.py` | `/tmp/p4a-requal-pytest-sv-dual` | 1 passed; one `-j 1` Verilator compile and short run | 397,624 KiB | 811,121 bytes |
| `tests/test_p4a_axi4lite_generated_sv_legacy_behavior.py` | `/tmp/p4a-requal-pytest-sv-legacy` | 1 passed; one `-j 1` Verilator compile and short run | 397,980 KiB | 844,882 bytes |
| `tests/test_p4a_axi4lite_generated_vhdl_core_smoke.py` | `/tmp/p4a-requal-pytest-vhdl-core` | 1 passed; one GHDL analysis, elaboration, and short run | 7,964 KiB | 8,940 bytes |

The first invocation used `pytest -q -s --basetemp=/tmp/p4a-requal-pytest-sv-core tests/test_p4a_axi4lite_generated_sv_core_smoke.py`. It failed in collection because that entry point did not put the worktree on Python's import path. It never entered the test, so it supplies no SV core generated-wrapper requalification evidence. Per the one-attempt boundary, that file was not rerun. The remaining three files used `python -m pytest -q -s` with their stated isolated roots. The legacy run printed `GENERATED_LEGACY_BOUNDARY_PASS` with AW acceptance at cycle 2, WB launch at 3, W acceptance at 8, ACK at 10, and BVALID at 11. The dual and VHDL runs printed their respective `GENERATED_DUAL_SMOKE_PASS` and `GENERATED_VHDL_CORE_SMOKE_PASS` markers.

The optional pure public SV core opt-in test ran without HDL: `python -m pytest -q --basetemp=/tmp/p4a-requal-pytest-public-sv tests/test_p4a_axi4lite_public_sv_core_optin.py` yielded 30 passed. `python -m py_compile` on the four owned tests and `git diff --check` passed.

This run requalifies the generated SV dual, SV legacy, and VHDL core scenarios under the new pins. The SV core smoke scenario remains unqualified by this run because collection failed before execution. Broad AXI4-Lite protocol qualification and P2-B/P4-A remain Open.

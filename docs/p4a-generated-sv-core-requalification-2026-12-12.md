# P4-A generated SV core smoke requalification, 2026-12-12

This single corrected invocation starts from accepted Wrapper foundation `11a3c30957bf78291de80542c2cde02f9bf28f6a`. It qualifies only `tests/test_p4a_axi4lite_generated_sv_core_smoke.py`; no source or test changed for this run.

All five SHA-256 pins in that test matched direct hashes of the current sources:

| Source | SHA-256 |
| --- | --- |
| `main.py` | `80059df99177de37dd865ebc52c6c51a1104765039ed4e4843694ac9407c2975` |
| `core/make_wrapper.py` | `d2edf981cae52aa1c849aaaa160f1593e0c4f0e8fd61153015f54b6924d9962b` |
| `core/bus_defines.py` | `e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5` |
| `templates/wrapper_sv.j2` | `4313cbbd271491b618e3a62e37f9976835ed99ea4142c192a2475ea49548f9c3` |
| `internal/axi4lite_to_wishbone.sv` | `b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a` |

Preflight measured `MemAvailable=25,203,388 KiB` (required: at least 12 GiB) and `/tmp` free `16,152,748,032 bytes` (required: at least 4 GiB). Verilator was available at `/usr/bin/verilator`, and the isolated pytest root did not exist before invocation.

The test file was invoked exactly once from this worktree with:

```sh
python -m pytest -q -s --basetemp=/tmp/p4a-requal-pytest-sv-core-corrected tests/test_p4a_axi4lite_generated_sv_core_smoke.py
```

Result: exit 0, `1 passed in 5.00s`. The test performed one `-j 1` Verilator compile and one short run in its own `/tmp/p4a-generated-core-*` scratch root. It asserted `GENERATED_CORE_SMOKE_PASS` in the short run output and printed `generated-wrapper compile and short run passed; peak_rss_kib=398716 scratch_bytes=800765`. Peak compile RSS was **398,716 KiB**; scratch size at metric capture was **800,765 bytes**. Pytest also emitted a `pytest_asyncio` deprecation warning about the unset `asyncio_default_fixture_loop_scope` option.

The earlier invocation recorded in `docs/p4a-generated-wrapper-pin-requalification-2026-12-12.md` remains a separate collection failure: the `pytest` entry point exited 2 with `ModuleNotFoundError: No module named 'main'` before HDL execution. This corrected `python -m pytest` invocation supplies the previously missing SV core smoke result. It establishes only the generated SV core compile and idle short-run smoke scenario; broad AXI4-Lite protocol qualification, opt-in behavior, and P2-B/P4-A closure are outside this result.

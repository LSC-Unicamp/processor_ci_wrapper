# P4-A generated VHDL AXI4-Lite declaration correction, 2026-12-12

This bounded correction uses a Wrapper child worktree at accepted foundation `eae43b9`. The earlier failed attempt and its exact `fixture.vhd:115` diagnostic remain in `docs/p4a-axi4lite-generated-vhdl-core-smoke-2026-12-12.md`; this is a separate follow-up result.

For a VHDL AXI-Lite core with one memory interface, `generate_wrapper` now splits the existing adapter text at `u_AXI4Lite_to_Wishbone :`. The 19 adapter `signal` declarations render before the architecture `begin`; the unchanged entity instance and its port associations render after `begin`. The adapter generic map still specifies 32-bit address and data widths and omits `DECOUPLED_WRITE_OPT_IN`, whose declaration defaults to `false`. Other bus adapters, SystemVerilog paths, and the dual-memory path are outside this correction.

The focused test pins these source hashes before generation:

| Source | SHA-256 |
| --- | --- |
| `main.py` | `f191fed397ab2dfbc42d2d11f439cd996f4dc772253eb488850bcb69f6153d13` |
| `core/make_wrapper.py` | `f33b60709199e9c34adbdccc642695a6474e025e35114fa0c0ca354e14e2bbbb` |
| `core/bus_defines.py` | `8c373efb37667bb374631585dfe73664f83e71fc146bf787fd2a5300f4bb2e67` |
| `templates/wrapper_vhdl.j2` | `2aeb33a8d5ff876fd3536b00b2e70e9e28d5ae3740aee299933b5f3d4f9d4ea9` |
| `internal/axi4lite_to_wishbone.vhd` | `5bc44e0de92a13abe76556ef1df5cb3be43ea0835abec34ffb092f7a025c440b` |

The test asserts that all 19 adapter signals occur in the architecture declaration region and none occur in its concurrent region. It also asserts that the sole adapter instance occurs in the concurrent region, with the existing generic and `wb_err_i` checks. Preflight found about 25.1 GiB `MemAvailable` and 16,156,721,152 bytes free on `/tmp`, exceeding the 12 GiB and 4 GiB thresholds. The test used one isolated `/tmp/p4a-generated-vhdl-core-*` root and one fresh GHDL VHDL-2008 analysis, then one elaboration and short run within the 90-second cap.

`python -m pytest -q -s tests/test_p4a_axi4lite_generated_vhdl_core_smoke.py` passed: **1 passed**. The run printed `GENERATED_VHDL_CORE_SMOKE_PASS`. Peak GHDL analysis process RSS was **7,752 KiB**; scratch usage before cleanup was **8,940 bytes**. The initial `pytest` entry-point command did not collect the test because it could not import `main`; it never invoked GHDL. The subsequent `python -m pytest` command is the only GHDL attempt for this correction.

This result establishes generated 32-bit, core-only wrapper analysis, elaboration, and a short idle run. It does not establish full AXI4-Lite behavior, a public opt-in route, dual-memory support, or milestone closure.

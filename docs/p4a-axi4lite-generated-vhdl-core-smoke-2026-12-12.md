# P4-A/P2-B generated VHDL AXI4-Lite core smoke, 2026-12-12

This bounded check runs in a new Wrapper child worktree based on accepted foundation `514b31d`. The only probe is `tests/test_p4a_axi4lite_generated_vhdl_core_smoke.py`. It pins byte SHA-256 before generation:

| Source | SHA-256 |
| --- | --- |
| `main.py` | `f191fed397ab2dfbc42d2d11f439cd996f4dc772253eb488850bcb69f6153d13` |
| `core/make_wrapper.py` | `88798a8002072cb3d03bd2ca440225ffff215f2191b87880c275ef8542117d4f` |
| `core/bus_defines.py` | `8c373efb37667bb374631585dfe73664f83e71fc146bf787fd2a5300f4bb2e67` |
| `templates/wrapper_vhdl.j2` | `06df156adbbcf3bb85d25f4dc7c8d34a437b50a872914f8e223d752fbd7e84cf` |
| `internal/axi4lite_to_wishbone.vhd` | `5bc44e0de92a13abe76556ef1df5cb3be43ea0835abec34ffb092f7a025c440b` |

The fixture authors a 32-bit VHDL core with idle AXI-Lite outputs and explicit connections for all 19 AXI-Lite signals. Its authored config selects `interface.bus_type="AXI-Lite"` and `memory_interface="Single"`. The test calls public `main.build_wrapper`, with actual `generate_instance_vhdl` and `generate_wrapper` rendering. It supplies the authored entity text at the expensive `process_vhdl` boundary and suppresses built-in validation, so only the bounded GHDL invocation tests the emitted wrapper. The generated `processorci_top` contains exactly one `u_AXI4Lite_to_Wishbone` entity instance. Its generic map selects `ADDR_WIDTH => 32` and `DATA_WIDTH => 32`, and omits `DECOUPLED_WRITE_OPT_IN`. The pinned adapter declares that generic `boolean := false`, so this instance selects the legacy branch. Its `wb_err_i` input is tied to `'0'`. This is evidence from the generated wrapper, distinct from standalone opt-in adapter tests.

Preflight passed: `/proc/meminfo` reported `MemAvailable: 26310132 kB` (about 25.1 GiB) and `/tmp` had 16,156,610,560 bytes free. GHDL 6.0.0 was available. The test used an isolated `/tmp/p4a-generated-vhdl-core-*` root, VHDL-2008, a 90-second analysis timeout, and `/usr/bin/time` to measure peak process RSS. The one analysis returned exit 1 in the focused pytest invocation, with peak process RSS **7,252 KiB** and **7,990 scratch bytes** before cleanup. No elaboration or simulation run occurred.

The exact first GHDL diagnostic was:

```text
/tmp/p4a-generated-vhdl-core-chwgvje5/output/fixture.vhd:115:1:error: unexpected token 'signal' in a concurrent statement list
signal AWADDR   : std_logic_vector(31 downto 0);
^
```

The emitted adapter text places `signal AWADDR` and the remaining AXI-Lite signal declarations in the architecture statement region after `begin`. `templates/wrapper_vhdl.j2` inserts `bus_adapter` after its `begin`, while `core/bus_defines.py`'s `axi4_lite_adapter_vhd` begins with those declarations. This is a generated VHDL syntax failure before wiring or behavior can be checked. No production source was edited and the GHDL attempt was not repeated. The focused pytest result is **1 failed** at the compile-success assertion, preserving the first diagnostic. A subsequent `py_compile` of the test and `git diff --check` passed; the RSS parser was adjusted afterward to read the numeric peak from `/usr/bin/time`'s failure output, without another GHDL call.

This probe identifies one generated 32-bit, core-only wrapper compile blocker and its default adapter generic selection. It does not qualify full AXI4-Lite behavior, production opt-in selection, dual memory, or P4-A/P2-B milestone closure.

# P4-A public SV core-only opt-in read-first checkpoint

Base: clean `658a2c7e56aa55de6b02d5f6a8aedf8794af21ac`. This is one synthetic, selected 32-bit SystemVerilog AXI4-Lite core-only fixture generated through the actual `main.build_wrapper` public path with authored `interface.decoupled_write_opt_in=true`. The frozen 13-row ledger is unchanged. P2-B and P4-A remain Open; F03x remains simulation-only. No general AXI4 support or milestone closure is claimed.

The generated `fixture_core Processor` binds `.clk_i(clk_core)` and `.rst_ni(~rst_core)` and all eight adapter feedback inputs to matching signals: `AWREADY`, `WREADY`, `BRESP`, `BVALID`, `ARREADY`, `RDATA`, `RRESP`, `RVALID`. Exactly one `u_AXI4Lite_to_Wishbone` instance has `ADDR_WIDTH=32`, `DATA_WIDTH=32`, and exactly one `.DECOUPLED_WRITE_OPT_IN (1)` parameter. The built-in validation call is mocked, as in the prior public runtime fixture; the emitted wrapper, synthetic Processor, adapter, independent slave and bench are compiled and run together by Verilator. The selected configuration uses a complete bare-identifier AXI-Lite connection map.

The Processor offers AR first and holds ARVALID until accepted. It offers AW while the read response is held under RREADY-low, holds AWVALID until accepted, and later offers W and holds WVALID until accepted. RREADY and BREADY rise only after their respective responses have been held. The independent slave waits for four falling-edge request samples before each ACK. The read request oracle checks `WE=0` and address `0x00002084`; the read response data is fixed at `0xD15EA5E5` and the slave data input is cleared after ACK, checking that held RDATA remains latched. No read `SEL` meaning is assumed. The later write oracle checks `WE=1`, address `0x00001040`, data `0xA1B2C3D4`, and `SEL=0xD`. The bench checks stable WB request fields through ACK, exact accepted AR/R/AW/W/B and WB request/ACK counts, stable OKAY R/B responses, and no duplicate request or response for six cycles after B consumption.

Preflight: `MemAvailable=25,088,312 KiB` (25,690,431,488 bytes) and `/tmp` free `16,152,969,216` bytes at launch, above the 12 GiB and 4 GiB gates. Source SHA-256 pins:

| Source | SHA-256 |
| --- | --- |
| `main.py` | `6fbf107ed99d9195bbba95a94539158a311624aeb1b81598e336a20770e0a981` |
| `core/make_wrapper.py` | `fb970c0fa4120f4ff566a4242be41fb38ec5603bece943e83c2c610b54e54b96` |
| `core/bus_defines.py` | `e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5` |
| `templates/wrapper_sv.j2` | `4313cbbd271491b618e3a62e37f9976835ed99ea4142c192a2475ea49548f9c3` |
| `internal/axi4lite_to_wishbone.sv` | `b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a` |
| Embedded synthetic `CORE` text | `c329243ab4df8c6d83925e43a184f6b9a783a27d17085c3982e15e81f9ff079a` |
| Embedded synthetic `BENCH` text | `8a4186a3abb94e60bb528c4891c29946f846533c7b10bd6459ea0c4dee1db048` |

One resource-gated executable test was invoked with:

```sh
python -m pytest -q -s --basetemp=/tmp/p4a-public-sv-readfirst-task_f25f50339030 tests/test_p4a_axi4lite_public_sv_core_optin_read_first.py::test_public_generated_sv_core_optin_read_first
```

Isolated scratch root: `/tmp/p4a-public-sv-readfirst-75ieskkh`. Exact compile argv:

```json
["/usr/bin/time", "-f", "%M", "-o", "/tmp/p4a-public-sv-readfirst-75ieskkh/peak-rss-kib.txt", "/usr/bin/verilator", "--binary", "--timing", "--Wno-fatal", "-j", "1", "-DSIMULATION", "--top-module", "tb", "--Mdir", "/tmp/p4a-public-sv-readfirst-75ieskkh/obj", "/tmp/p4a-public-sv-readfirst-75ieskkh/tb.sv", "/tmp/p4a-public-sv-readfirst-75ieskkh/output/fixture.sv", "/tmp/p4a-public-sv-readfirst-75ieskkh/source/fixture_core.sv", "/home/gabcro/orca/workspaces/processor_ci_wrapper/wrapper-p4a-public-optin-readfirst/internal/axi4lite_to_wishbone.sv"]
```

Exact run argv: `["/tmp/p4a-public-sv-readfirst-75ieskkh/obj/Vtb"]`. There was one compile and one short run, both passed. Peak compile process RSS was `399,964 KiB`; scratch bytes before temporary cleanup were `910,980`. No XML was produced. Compile output was captured by pytest; no separate persistent log was retained. The simulation printed:

```text
PUBLIC_SV_OPTIN_READ_FIRST_PASS ar=2 read_wb=3 read_ack=6 r=7 r_consume=20 aw=21 w=26 write_wb=27 write_ack=30 b=31 b_consume=42 held_r=13 held_b=11 ar_wait=0 aw_wait=10 w_wait=0
```

The first mismatch was **none**. Accepted event order was AR 2, read WB 3, read ACK 6, first R 7, R consumption 20, AW 21, W 26, write WB 27, write ACK 30, first B 31, B consumption 42. Counts were AR/AW/W/R/B = `1/1/1/1/1` and WB request/ACK = `2/2`. AW was offered under backpressure for ten cycles before acceptance. The directly implicated pure emitted-binding test passed. Python syntax and `git diff --check` passed.

This result qualifies only the selected generated SV core-only opt-in fixture. Other widths, topologies, protocols, concurrency, and broader adapter behavior remain unqualified.

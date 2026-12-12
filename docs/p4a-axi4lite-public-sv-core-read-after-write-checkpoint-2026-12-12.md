# P4-A public SV core-only opt-in read-after-write checkpoint

Base: clean `905feab`. This is one synthetic, selected 32-bit SystemVerilog AXI4-Lite core-only fixture generated through `main.build_wrapper` with authored `interface.decoupled_write_opt_in=true`. The frozen 13-row ledger is unchanged. P2-B and P4-A remain Open; F03x remains simulation-only. No general AXI4 support or production default is claimed.

The generated `fixture_core Processor` instance has the clock/reset associations `.clk_i(clk_core)` and `.rst_ni(~rst_core)` and all eight adapter feedback inputs bound to their matching signals: `AWREADY`, `WREADY`, `BRESP`, `BVALID`, `ARREADY`, `RDATA`, `RRESP`, `RVALID`. The sole generated `u_AXI4Lite_to_Wishbone` instance has `ADDR_WIDTH=32`, `DATA_WIDTH=32`, and exactly one `.DECOUPLED_WRITE_OPT_IN (1)` parameter. The built-in validation call is mocked, as in the prior public runtime fixture; the emitted wrapper, synthetic Processor, adapter, independent slave, and bench are compiled and run together by Verilator. The selected configuration uses a complete bare-identifier AXI-Lite connection map.

The Processor holds AWVALID until its AW handshake, offers WVALID later and holds it until its W handshake, then offers a distinct ARVALID during B backpressure and holds it until its AR handshake. BREADY and RREADY rise only after their responses have been held. The slave waits for four falling-edge request samples before each ACK. Its write oracle checks `WE=1`, address `0x00001040`, data `0xA1B2C3D4`, and `SEL=0xD`; its separate read oracle checks `WE=0` and address `0x00002084`. The read response is fixed at `0xD15EA5E5`, then the slave data input is cleared, so the held RDATA check also covers latching. No read `SEL` meaning is assumed. The bench checks stable WB request fields through ACK, exact accepted AW/W/AR/B/R and WB request/ACK counts, stable OKAY B/R responses, and no duplicate request or response for six cycles after R consumption.

Preflight: `MemAvailable=24,987,780 KiB` (25,625,317,376 bytes) and `/tmp` free `16,152,973,312` bytes, above the 12 GiB and 4 GiB gates. Source SHA-256 pins:

| Source | SHA-256 |
| --- | --- |
| `main.py` | `6fbf107ed99d9195bbba95a94539158a311624aeb1b81598e336a20770e0a981` |
| `core/make_wrapper.py` | `fb970c0fa4120f4ff566a4242be41fb38ec5603bece943e83c2c610b54e54b96` |
| `core/bus_defines.py` | `e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5` |
| `templates/wrapper_sv.j2` | `4313cbbd271491b618e3a62e37f9976835ed99ea4142c192a2475ea49548f9c3` |
| `internal/axi4lite_to_wishbone.sv` | `b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a` |
| Embedded synthetic `CORE` text | `91b93fdb5018f2a8f49e4f115bce17e554ff4b62d5620e941f1be66959434368` |
| Embedded synthetic `BENCH` text | `2f0c59e2a0e80468b82c6414b95375b2fb29adcc3bec8ffab8018235a69a6bf9` |

One resource-gated executable test was invoked with:

```sh
python -m pytest -q -s --basetemp=/tmp/p4a-public-sv-readwrite-task_b25aaefd609e tests/test_p4a_axi4lite_public_sv_core_optin_read_after_write.py::test_public_generated_sv_core_optin_read_after_write
```

Isolated root: `/tmp/p4a-public-sv-readwrite-lrh0ofi3`. Exact compile argv:

```json
["/usr/bin/time", "-f", "%M", "-o", "/tmp/p4a-public-sv-readwrite-lrh0ofi3/peak-rss-kib.txt", "/usr/bin/verilator", "--binary", "--timing", "--Wno-fatal", "-j", "1", "-DSIMULATION", "--top-module", "tb", "--Mdir", "/tmp/p4a-public-sv-readwrite-lrh0ofi3/obj", "/tmp/p4a-public-sv-readwrite-lrh0ofi3/tb.sv", "/tmp/p4a-public-sv-readwrite-lrh0ofi3/output/fixture.sv", "/tmp/p4a-public-sv-readwrite-lrh0ofi3/source/fixture_core.sv", "/home/gabcro/orca/workspaces/processor_ci_wrapper/wrapper-p4a-public-optin-readwrite/internal/axi4lite_to_wishbone.sv"]
```

Exact run argv: `["/tmp/p4a-public-sv-readwrite-lrh0ofi3/obj/Vtb"]`. There was one compile and one short run, both passed. Peak compile process RSS was `398,768 KiB`; scratch bytes before temporary cleanup were `905,024`. No XML was produced. Compile output was captured by pytest, and no separate persistent log was retained. The simulation printed:

```text
PUBLIC_SV_OPTIN_READ_AFTER_WRITE_PASS aw=2 w=8 write_wb=9 write_ack=12 b=13 b_consume=23 ar=24 read_wb=25 read_ack=28 r=29 r_consume=38 held_b=10 held_r=9
```

The first mismatch was **none**. The event order was AW 2, W 8, write WB 9, write ACK 12, first B 13, B consumption 23, AR 24, read WB 25, read ACK 28, first R 29, R consumption 38. Counts were AW/W/AR/B/R = `1/1/1/1/1` and WB request/ACK = `2/2`. The directly implicated pure emitted-binding test also passed. Python syntax and `git diff --check` passed.

This result qualifies only the selected generated SV core-only opt-in fixture. Other widths, topologies, protocols, concurrency, and broader adapter behavior remain unqualified.

# Public generated VHDL AXI4-Lite core active checkpoint

Foundation: `628cddb695553b42624f029f5f4b8173e1b5cad2`. This fixture selects the authored VHDL AXI-Lite Single `decoupled_write_opt_in: true` route with identity Processor port connections. It does not select the option for other modes or change production source.

## Pinned inputs

| File | SHA-256 |
| --- | --- |
| `main.py` | `535773c986c42597c776ebd7429098bb7e4ae8dd6261e011d7f8dbc200b4bf05` |
| `core/make_wrapper.py` | `7a420435d491ebb62c9f8c63f89cf5db4a25b3be89a0bf4347df47da24b9d3d4` |
| `core/bus_defines.py` | `e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5` |
| `internal/axi4lite_to_wishbone.vhd` | `5bc44e0de92a13abe76556ef1df5cb3be43ea0835abec34ffb092f7a025c440b` |
| `templates/wrapper_vhdl.j2` | `2aeb33a8d5ff876fd3536b00b2e70e9e28d5ae3740aee299933b5f3d4f9d4ea9` |

## One bounded execution

The initial `python -m pytest -q tests/test_p2b_axi4lite_vhdl_feedback_binding.py tests/test_p4a_axi4lite_public_vhdl_core_active.py` passed **16 tests**, including one GHDL analysis, elaboration and 290 ns run. That first version checked two WB requests and two ACKs but did not witness the Processor's `done` state, so its exact AXI handshake totals remained unproved. Its numeric resource output was hidden by pytest's default capture.

After adding a single-use Processor completion marker, `python -m pytest -q -s tests/test_p4a_axi4lite_public_vhdl_core_active.py` passed **1 test** with one new GHDL analysis, elaboration and bounded run in a fresh private root. Preflight found 24,354,380 KiB MemAvailable and 15,684,932 KiB free in `/tmp`, above the 12 GiB and 4 GiB thresholds. The analysis peak RSS was **7,340 KiB** and final scratch was **14,287 bytes**. The checked analysis argv was `/usr/bin/time -f %M -o <private-root>/rss-kib.txt /usr/bin/ghdl -a --std=08 internal/axi4lite_to_wishbone.vhd <private-root>/source/fixture_core.vhd <private-root>/output/fixture.vhd <private-root>/tb.vhd`; elaboration was `ghdl -e --std=08 tb`, and the run was `ghdl -r --std=08 tb --assert-level=error --stop-time=290ns`.

The synthetic Processor offers AW ahead of W, waits three cycles before W, holds BREADY low, then offers one AR and holds RREADY low. The independent Wishbone sink checks the write address `0x00001040`, data `0x12345678`, and strobe `0xE`, checks the read address `0x00002080`, checks request stability until its delayed ACK, and returns `0x89ABCDEF`. Its bounded final assertion observed exactly two WB requests, two ACKs and no active WB request at 280 ns. The Processor checks B/R values and held intervals, rejects duplicate handshakes, and emits exactly one `PROCESSOR_AXI_DONE aw=1 w=1 b=1 ar=1 r=1` marker only after its final state asserts those counts. The Python test requires that marker and the separate sink pass marker. The read WB select mask is not asserted because this selected adapter does not establish a read-mask contract.

This is one generated 32-bit VHDL core-only true profile. It does not qualify dual topology, false/default behavior, general protocol fairness, error response, reset interruption, production selection for another interface, or milestone closure. P2-B and P4-A remain Open; F03x remains simulation-only.

# P4-B current public machine profile decision — 2026-12-14

**Decision:** P4-B remains open at Wrapper `e58a690ffedb97bb5a788ffbf6f10368ed9dded5`.
The eight Phase 2 selected public routes have checked external CPU roles and
bindings, but no single typed job yet admits the physical backing arrangement
and all of the P4-B width, address, mask, reset and clock settings together.
This is a source-only decision. It adds no support profile, checklist row or
runtime result.

## Exact boundary

| Selected public route | Established external role and validation boundary | P4-B disposition |
| --- | --- | --- |
| PicoRV32 SV Wishbone Single | One observed unified external bus. The generated Single validation can select `single_shared`, and the accepted same-address harness control writes and reads its one 32-bit store. | One selected harness backing is evidenced; the CPU's internal physical storage and general electrical parameters are not inferred from the port count. |
| VexRiscv SV Wishbone Dual SIMULATION | Source-distinct iBus instruction and dBus data roles; the pinned direct plan explicitly says `physical_storage='unknown'`. Its public staged check uses two independent error-free external sinks and tests word30-to-byte32 conversion on a finite instruction/data schedule. | Two external endpoints and independent fixture sinks do not prove two physical CPU RAMs or a shared-storage policy. |
| AHB-Lite, AXI4-Lite and simple one-beat AXI4 Single, each SV and VHDL | Each named selected fixture has one checked public CPU/adapter endpoint and a response-aware validated promotion. | Protocol receipt and one external role do not specify an independently verified physical storage arrangement, address base or system endian policy. |

The selected set and its limits are fixed by
[the current Phase 2 route decision](p2-current-tip-route-closure-2026-12-14.md).
Historical F03x/T02x/NEORV32 split-role receipts and named AXI Dual mapping
receipts are outside this selected set. In particular, `two_memory` is a
legacy interface switch, not proof of backing count:
`core/interface_topology.py` returns `physical_storage='unknown'` by default,
and `core/pinned_vhdl_split_topology.py` explicitly preserves that distinction.

The validator has a narrower **explicit harness** choice. With
`validation_backing` set, `core/hdl_process.py` accepts only `single_shared`
or `dual_separate`, requires 32-bit memory roles, checks the selected wrapper
ports, rejects a Dual/shared claim for lack of an arbiter, requires a separate
DATA image for `dual_separate`, and rejects role/choice disagreement before
build work (lines 819–846 at the pin below). This is a useful fail-closed
validation contract, not a typed generation-job storage declaration. The
standard SV verification top instantiates one 32-bit `Memory` for CORE and,
under `ENABLE_SECOND_MEMORY`, a distinct `SecondMemory` for DATA. The VHDL
rendered top similarly has `MainMemory` and optional `SecondMemory`. These
facts prove the selected harness topology when its choice and wrapper are
checked; they do not reveal storage inside a CPU or outside that harness.

## Width, address and clock classification

| Quantity | Pinned behavior | Admission still needed |
| --- | --- | --- |
| 32/64-bit width | `core/hdl_process.py` permits SV DATA widths 32 or 64 with exact wide wrapper ports, rejects VHDL DATA width other than 32, and limits explicit `validation_backing` to 32-bit roles (lines 819–825, 890–912). `internal/memory.sv` stores 32-bit words and projects a 64-bit beat over two words. | Keep a 64-bit synthetic responder profile separate from the eight selected 32-bit routes. Reject any requested 32-to-64 or 64-to-32 CPU conversion without a source-backed bridge, exact lane oracle and generated-job receipt. |
| Address and alignment | The SV responder uses a 32-bit byte address, word index `addr[BIT_INDEX:2]`, and under strict checks a 4-byte aligned full-beat range. The accepted 64-bit Option A is a 4-byte sliding window: beats at `0x40` and `0x44` overlap; `0x42` rejects. Vex's selected direct plan explicitly shifts its 30-bit *word* address left two bits to a 32-bit byte address. | Name address unit and base per endpoint. Admit the Vex conversion only with its pinned endpoint; do not transfer the synthetic sliding rule or base zero to other cores from a responder test. |
| Mask and endian | The SV responder pairs select bit `lane*4+byte` with the same data byte in each 32-bit backing word. The VHDL responder has fixed 32-bit ports. | Declare per-profile byte-lane order and the core-to-system endian mapping. The responder's positional lane wiring alone is not system endianness proof. |
| Reset and clock | Both verification tops wire `clk` and `rst_n` to the wrapper and clock each memory on `clk`. SV memory cancellation on active-low `rst_n` is opt-in through `WRAPPER_SV_DUAL_CANCEL_SINK`; Vex's pinned CPU reset is active high and maps to `rst_core`. | Pin clock edge, reset polarity, clock-enable behavior and startup release order in the effective job, then check a pending transaction across reset on the exact selected route. Clock port presence alone does not admit those settings. |

## Smallest next implementation

Add a versioned, exact selected-route machine-profile receipt at the typed
job boundary, before candidate staging. Its separate fields should state
CPU external roles, **verified harness backing** (`single_shared`,
`dual_separate`, or unsupported), CPU physical backing (`unknown` unless
independently observed), endpoint address unit/base, data width, mask/lane
order, endian policy, alignment, reset polarity, clock edge/enable and startup
sequence. Bind it to selected source and generated wrapper hashes. Admit only
the exact eight public selections with properties already proved; a missing
property must remain unknown and reject a request that depends on it. Keep
the existing 64-bit responder Option A as a separate synthetic profile until
a selected CPU width conversion and address policy are verified.

For the backing clause, use one independent same-address write/read oracle
through the selected Single harness and one through a selected Dual harness
with distinct images and cross-port read-after-write assertions. The existing
32-bit harness control is a starting receipt, not an assertion about CPU
physical RAM. For the parameter clause, follow with exact selected-route
address/lane and reset/clock fixtures. No production code was changed here
because a guard on only `validation_backing` would leave generation and
effective-job admission untouched.

## Source and check pins

All hashes below were read from this isolated worktree at `e58a690`:

| Source | SHA-256 |
| --- | --- |
| `main.py` | `95eb150edbc44a1860ad709f52e5913696f017acd9f321262c60d2481578d654` |
| `core/hdl_process.py` | `475dfaac3201f10cfbff9021fab30137bed85f563101e875bea5735d1aee8ae8` |
| `core/interface_topology.py` | `a92341946da55d8c906eedb3ac8311b48081bcbb1b4058df247f82e80decc0fc` |
| `internal/verification_top.sv` | `3b86c2f115d5dfde03dd95c5989a10554881880dcd501fa625810c685eb389bb` |
| `internal/verification_top.vhd` | `08b9ce18ae6b655025c697bc263d382780922b09eedf0f19726d4e0f2fec52dc` |
| `internal/memory.sv` | `eb742c59324e1ac6435ce8bc1cea5055eb83f79a443f65b7293c5fd82bc2ad4a` |
| `internal/memory.vhd` | `6860b343fbdfd45596bf18cde7c6bc8efa089d160bb90276bbe6bd4e94cce7c4` |

Focused existing pure checks:
`python3 -m pytest -q
tests/test_p1b_validation_backing_choice.py::test_backing_choice_roles_images_and_cli_fail_closed
tests/test_p1b_sv64_data_width_preflight.py::test_pinned_64bit_data_ports_admitted_and_32bit_rejected
tests/test_interface_topology.py` passed **8 tests, 14 subtests** in 0.20 s.
They cover fail-closed choice/width/role distinctions without a simulator.
No HDL, broad suite or new behavioral evidence was run for this decision.

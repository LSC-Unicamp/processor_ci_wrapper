# Aquila native-to-named AXI Dual bridge boundary

Foundation: accepted Wrapper `c994558`. This source-only audit uses the
byte-pinned 27-file Aquila selection and `SIMULATION` patch admitted in the
[native top receipt](p2a-aquila-native-top-admission-2026-12-14.md). No
production bridge, config, patch, checklist or ledger was changed. No HDL
tool, simulator, model or test ran.

## Line width decision

`CLSIZE=32` is **not a supported selected source variant**. The selected
`aquila_config.vh` defines `CLP=256` without `ARTY`, or 128 with `ARTY`;
the saved Verilator observation resolves `aquila_top.CLSIZE=256`. Among the
27 selected files, `CLSIZE`/`MAX_CLSIZE`/`CLP` occur in exactly these eight:
`aquila.v`, `aquila_M_IMEM_PORT.v`, `aquila_M_DMEM_PORT.v`,
`core_rtl/aquila_config.vh`, `core_rtl/aquila_top.v`,
`core_rtl/atomic_unit.v`, `core_rtl/dcache.v`, and `core_rtl/icache.v`.
Both caches derive `WORD_BITS=$clog2(CLSIZE/XLEN)`, use it in address slices
and line alignment, and contain fixed 128/256-bit word selections under the
board macro. At `CLSIZE=32`, `WORD_BITS=0` breaks that reviewed layout;
the selected source has no 32-bit cache-line branch. The outer `aquila.v`
also sets `MAX_CLSIZE=CLP`, chooses `CLP/32` as the IMEM/DMEM burst length,
and its two AXI port modules assemble four ARTY or eight KC705 32-bit
response beats. A lone `aquila_top.CLSIZE=32` override would not change
those outer module widths or burst counts. The atomic unit uses CLSIZE-wide
data and fixed top-word slices. No 32-bit parameter override is admitted.

The **selected patched `aquila_top` is a different path from the outer
`aquila` AXI burst wrapper**. Under the exact `SIMULATION` patch,
`p_i_code = M_IMEM_data_i[XLEN-1:0]` and
`p_d_mem2core = M_DMEM_data_i[XLEN-1:0]`; their `done_i` pins directly
feed CPU ready. The patch drives `M_DMEM_data_o` as 224 zero high bits
followed by the 32-bit `p_d_core2mem`, and exposes `p_d_byte_enable` as
`sim_data_sel_o`. It directly drives `M_IMEM_strobe_o/addr_o` and
`M_DMEM_strobe_o/addr_o/rw_o` from the CPU request wires, bypassing the
cache master outputs. The caches still exist in the elaborated hierarchy,
but their 256-bit fill/eviction path does not supply these selected CPU
response wires. Therefore **eight one-beat transactions are not required
to deliver one response to this exact patched CPU path**. An unpatched
cache path or the outer `aquila` AXI port path would need a reviewed
four/eight-beat line policy; neither is covered by the candidate below.

## Finite candidate: patched native 32-bit word bridge

The proposed separate profile would pin `aquila_top`, `SIMULATION`,
`HART_ID=0`, `XLEN=32`, `CLSIZE=256`, the 27-source/patch receipt and the
observed 21-port top. It would expose two distinct 32-bit named simple
AXI4 channels, one for IMEM reads and one for DMEM reads or writes, with
one 32-bit beat per *native CPU request*. It must never pass the native
256-bit ports directly to a 32-bit AXI adapter.

| Native request | Required bridge operation | Completion returned to Aquila |
| --- | --- | --- |
| `M_IMEM_strobe_o`, aligned `M_IMEM_addr_o` | Capture once; issue one primary AR with fixed reviewed ID, `ARLEN=0`, `ARSIZE=2`, and a supported single-beat burst; keep fields stable through acceptance. | On the matching one-beat OKAY R response, place its 32-bit word in `M_IMEM_data_i[31:0]`, zero high 224 bits and pulse `M_IMEM_done_i` once with data valid. |
| `M_DMEM_strobe_o`, `M_DMEM_rw_o=0`, aligned address | Capture once; issue one DATA AR under the same single-beat limits. | On matching OKAY R, drive the low word of `M_DMEM_data_i`, zero high bits and pulse `M_DMEM_done_i` once. |
| `M_DMEM_strobe_o`, `M_DMEM_rw_o=1`, aligned address, full-word `sim_data_sel_o=4'b1111` | Capture `M_DMEM_data_o[31:0]` and four strobes; issue one DATA AW/W with fixed ID, `AWLEN=0`, `AWSIZE=2`, `WLAST=1` and held fields until each accepted. The source already zeroes the high 224 data bits. | Pulse `M_DMEM_done_i` only after the matching OKAY B response. |

The candidate has **at most one outstanding request per native endpoint**;
it may retain one IMEM and one DMEM request independently, with no second
request accepted on either endpoint until its response and native strobe
rearm are resolved. Reset is active high at Aquila; the bridge must cancel
captured requests and suppress stale `done_i` after reset, while driving
active-low AXI reset consistently. A non-OKAY response or wrong ID/LAST
has no native error channel and must stop the selected test/profile rather
than fabricate a successful completion. The source-only audit does not
establish how long either CPU strobe stays asserted or whether back-to-back
requests have a low interval; a first-event trace is required to choose
and validate the exact capture/rearm rule before RTL is implemented.

## Rejection boundary

The source still drives `M_DEVICE_strobe_o = p_d_strobe && (data_sel==2)`
for the `0xC...` device region, while the patch also drives
`M_DMEM_strobe_o = p_d_strobe` without that decode. A bridge must reject a
visible `M_DEVICE_strobe_o` or device-range DMEM address **before issuing
any DATA AXI/Wishbone request**, avoiding a duplicate device transaction.
The internal `0xF...` system-device region and any other unmapped address
also need an explicit unsupported-address rejection; a first finite case
can restrict DMEM to the documented `0x8...`–`0xB...` DRAM range and IMEM
to an exact reviewed program region. Unaligned, subword or zero-strobe
writes, burst/overlap beyond the single-entry contract, unknown response
codes, cache-line fills/evictions and outer `aquila` port behavior are
unsupported.

`aquila_config.vh` enables the atomic unit, and `core_top` produces an
internal `data_is_amo_o`/`p_d_is_amo` signal. The selected native top does
**not** expose that flag; its patched DMEM outputs alone cannot reliably
distinguish an AMO from an ordinary data request. Therefore the bridge
cannot truthfully fail closed on AMO before issuing an AXI/Wishbone request
with the current top. Arbitrary-program support is blocked until a pinned
source change exposes an atomic indicator for admission, or a separately
proved, exact non-atomic workload restriction is enforced before execution.
Fences and cache maintenance likewise need an explicit policy. This
contract is a design candidate, not an admitted named AXI Dual profile.

The smallest next evidence is a source-pinned first-request trace for the
patched native top under a non-atomic, non-device word workload: capture
native strobe/address/data/byte-enable, one named AXI acceptance and one
matching response per IMEM/DMEM side, including reset and rearm. The atomic
visibility blocker must be resolved before a general public bridge can be
selected. P2-A and P4-A remain Open; physical storage remains unknown.

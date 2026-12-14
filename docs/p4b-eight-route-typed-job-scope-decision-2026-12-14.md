# P4-B eight-route typed-job scope decision — 2026-12-14

**Decision at Wrapper `2b989a387e70678c1115f46bc9cdf1f4a2a7c7ba`: P4-B remains
Open.** None of the eight [Phase 2 selected public routes](p2-current-tip-route-closure-2026-12-14.md)
has an `EffectiveJob` on its generation path. Adding a machine-profile key
only to `core/neutral_input.py` would leave all eight generated candidates
unbound. This checkpoint makes no schema or production change and does not
declare physical RAM from port count or from the validator's harness choice.

## Exact route and contract boundary

| Selected route | Current generation path | P4-B facts available now | Still unknown or unsupported |
| --- | --- | --- | --- |
| PicoRV32 SV Wishbone Single | `main.py` takes `typed_sv_direct`, renders the pinned one-file `picorv32_wb` plan and returns before neutral resolution (lines 1082–1098). | One observed unified external 32-bit Wishbone endpoint; a separate explicit 32-bit `single_shared` validation-harness receipt can state its *harness* backing, byte address/base zero, mask and memory clock facts when that validator option is used. | CPU physical storage, system endianness, general core base/alignment, reset startup and clock enable. The Phase 2 staged verdict is signature smoke. |
| VexRiscv SV Wishbone Dual SIMULATION | `main.py` takes the exact Vex selection and returns before neutral resolution (lines 1066–1080). | Source-distinct instruction/data external endpoints; the pinned plan retains `physical_storage='unknown'`, 30-bit word addresses shifted left two into 32-bit byte addresses, 32-bit data and four select bits. Its staged fixture uses two independent error-free sinks. | CPU physical backing, shared-memory arbitration, general base/endian policy, reset startup and unsupported width conversions. Two sinks are not proof of two CPU RAMs. |
| AHB-Lite, AXI4-Lite and simple one-beat AXI4 Single, SV and VHDL (six routes) | `selected_adapter_validate` requires one named family, excludes `typed_route`, and calls a family-specific validator on the staged candidate (`main.py` lines 1236–1250, 1987–2002). | Each finite selected profile has one checked external 32-bit endpoint and bounded adapter/response receipts. | The family-specific validator does not emit the standard `validation_machine_profile`. CPU physical backing, a bound harness backing, system endian, general address base/alignment and reset startup remain unadmitted for the generated job. |

The shared neutral resolver's `EffectiveJob` is immutable and carries the
resolved source list, top, design selections, tool options and provenance.
`processor_ci_configuration_contracts/job.py` records only
`integration.bindings` and wrapper VHDL generics from the authored
integration section (lines 139–171); it does not resolve its permissive
`integration.memory`, clocks or reset objects into typed machine facts.
`core/neutral_input.py` projects no memory, clock or reset profile (lines
75–112). `main.py` calls that projection only for the separate typed VHDL
binding path (lines 1309–1348), which the current eight-route Phase 2
decision lists as historical compatibility, not one of its selected routes.
Thus neither a neutral `EffectiveJob` digest nor a detached projection can
currently bind the P4-B quantities to an actual one of the eight candidates.

The explicit [validation-harness receipt](p4b-explicit-validation-harness-receipt-2026-12-14.md)
is narrower: it pins the standard 32-bit verification tops and memory
sources only when `validation_backing` is selected. It records CPU physical
backing, system endian and startup as unknown. It does not retroactively
turn a flat generation command or a family-specific staged validator into
a typed generation job. The accepted synthetic 64-bit Option A remains a
four-byte-aligned sliding-window responder fixture, not a selected CPU
32/64 conversion.

## Fixed P4-B quantity decision

| Roadmap quantity | Finite admission possible today | Required before a P4-B closure claim |
| --- | --- | --- |
| External CORE/DATA roles | Yes, per selected P2-A/P2-B receipt. Pico and six Single routes expose one external endpoint; Vex exposes distinct instruction/data endpoints. | Bind the exact role receipt to the same generated candidate and selected validation job. |
| Verified backing arrangement | Yes only for the explicit standard 32-bit validation harness: one store for `single_shared`, two separate instances/images for `dual_separate`; the Vex fixture has two independent external sinks. | Decide which backing model each *generated job* supports and verify shared and physically split read-after-write state with independent traffic. Leave CPU-internal storage `unknown` unless observed. |
| Width and mask | Selected endpoints and standard harness are 32-bit with four byte positions; SV synthetic memory separately accepts 64-bit lanes. | Declare supported endpoint-to-backing widths and fail before simulation on unsupported conversion. Do not transfer synthetic 64-bit evidence to a CPU path. |
| Address unit, base, alignment | Vex's exact 30-word-to-32-byte shift and the standard harness base-zero/index-by-four are source backed. The synthetic 64-bit Option A uses a four-byte sliding window. | State base and alignment per selected *effective* endpoint, test boundary and subword traffic, and reject unspecified base/conversion policy. |
| Endianness | Harness byte-select placement is known. | Choose and verify the core-to-backing byte order; positional select wiring alone does not establish system endianness. |
| Reset, clock enable and startup | Selected tops have observed clock/reset ports; the standard harness clocks memory on a rising edge and records ordinary SV memory reset as unknown. | Pin CPU reset polarity, enable behavior and release sequence, then test pending traffic and first request on that exact job. Unknown values cannot be treated as passing settings. |

## Concrete support choices

| Choice | Work and evidence needed | Effect on the unchanged P4-B criterion |
| --- | --- | --- |
| **A — first finite Pico Single SV profile (recommended increment)** | Add an opt-in profile at Pico's actual direct-generation boundary, bind source, checked plan, candidate and explicit standard-harness receipt. Admit only proven 32-bit Single behavior; reject requests for unknown physical/endian/reset properties. Run a focused shared-backing read-after-write plus address/mask and reset/clock fixture. | A useful first qualified profile, but **not closure** while the other seven selected routes remain in the declared public support set. |
| **B — all eight current selected routes** | Add a source/candidate-bound profile at each direct and named-adapter generation path; reconcile each family-specific validator's backing and machine settings. Qualify a physically split fixture, exact address/lane policy and reset/startup for each supported setting; mark unsupported conversions explicitly. | Can support a finite eight-route closure review once every original clause is met. |
| **C — include public 64-bit CPU conversion** | Add a real width-converting bridge and 32/64 oracle, with the accepted synthetic sliding-window alignment as an explicit selected profile, plus SV/VHDL support decisions. | Larger support set; current synthetic lane/overlap evidence is insufficient. |

The recommended implementation order is A, then B for the declared eight;
keep C unsupported until a real selected conversion exists. A change that
calls P4-B Closed after A alone, or treats unknown physical backing,
endianness or reset startup as a supported value, would weaken the frozen
criterion while the other seven routes stay declared. A narrower final
support set requires an explicit support-scope decision before closure. No
such decision is made here.

## Pins and check

| Item | SHA-256 at `2b989a3` |
| --- | --- |
| `main.py` | `4816626cd8f97f5cd8905d1aff1fff1ed638ab9d59c34fbf19fc627694ff1358` |
| `core/neutral_input.py` | `98ade2a1ba2756e3357e714094733e3d663afecd775f15bbd076ab46b24a1bc1` |
| Shared `processor_ci_configuration_contracts/job.py` | `c71ec77ca585982a061892b783aad848d380d40ac802412f2a938e5967637e39` |
| `core/hdl_process.py` | `93f820cbf0ef1ee69ef21352712ed0b7d6d097fe8afbfd0d23c8971962ef84a3` |
| `core/vexriscv_dual_direct_plan.py` | `fe4143ff1b2808d401d301a31ea0e5966fb276602ab290352d9e2ba2c99066fa` |

`python3 -m pytest -q tests/test_neutral_input.py` passed **5 tests** in
0.07 s. This checks the existing neutral projection and its detached
EffectiveJob relationship; no HDL was run. The decision is source analysis,
not a new runtime or generation receipt.

# P2-A current selected-profile decision

Read-only review at accepted Wrapper `d17495e`. This applies the three
unchanged [frozen P2-A clauses](active-phase0-1-2-4-freeze-ledger.md) to the
declared finite public selections. Source pins for this decision include
`main.py` SHA-256 `b1bf1a48e2680af44abe4c4ace19136de8c25515d403ea9ff167cfcd27446566`
and `core/verilator_port_evidence.py` SHA-256
`f3fbef6f9c5ef913232246d2349f294c2795f1d8d58515f29f48052d2e0cd738`.

| Selected public profile | Current top, protocol and role evidence |
| --- | --- |
| Pinned PicoRV32 SV Wishbone Single direct | `main.py::_build_typed_sv_direct_wrapper` hashes one source, supplies 25 explicit parameters, observes its top with Verilator and admits an explicit unified role through `core/observed_protocol.py`. |
| Named AXI4-Lite Single/Dual, SV and VHDL | `main.py` calls the separate `core/axi4lite*_selected_observation.py` observers before rendering. Each requires complete source-pinned top ports, clock/reset and its single or two-role topology; protocol identification precedes mapping. |
| Named simple AXI4 Single/Dual, SV and VHDL | `main.py` calls `core/simple_axi4*_selected_observation.py` before rendering. The Dual receipt has 44 exact ports, records distinct primary and `DATA_AXI_` endpoints, leaves primary traffic unclassified and physical backing unknown. |
| Named AHB Single, SV and VHDL | `main.py` calls `core/ahb_selected_observation.py` for the exact 13-port top, separate AHB-Lite identification and unified role. The VHDL public observation was requalified in `p2a-ahb-vhdl-selected-observation-requalification-2026-12-14.md`. |
| Pinned F03x and T02x VHDL Custom Dual | Their selected public paths replay saved GHDL semantic port/default-generic evidence against current source hashes, then consume `core/pinned_vhdl_split_topology.py`. The authored `two_memory=false` disagreement is explicit; physical storage stays unknown. |
| Pinned NEORV32 VHDL native-record Dual | `core/neorv32_record_binding.py` checks 20 source hashes, 47 authored typed generic actuals and saved GHDL record roles; `p2a-neorv32-selected-generic-value-observation-2026-12-14.md` separately records a disposable GHDL observation of all 47 values in the selected CPU instance. The role disagreement and unknown physical storage are retained. |

**Decision: P2-A remains Open under clause (1).** The earlier T02x/F03x
topology blocker described in `p2a-selected-profile-closure-assessment-2026-12-13.md`
is stale: both now have fail-closed selected receipts. A separate concrete
gap remains for *named SV* AHB, AXI4-Lite and simple AXI4 public routes.
Their observers reject authored parameter overrides but accept an otherwise
valid one-file parameterized top. `core/verilator_port_evidence.py::observe_sv_top`
asks Verilator for an elaborated JSON netlist and extracts only primary port
names, directions and resolved widths from the selected `MODULE`. Its
`PortEvidence` returns the interface, command and source hashes, with no
resolved parameter declaration/value set. Thus an unchanged channel-port
signature can be admitted without tool-grounded evidence of the top's
selected parameter values. Resolved port widths alone do not establish every
parameter actual. This review does not assert that any accepted fixture has
an incorrect value.

The smallest fail-closed implementation is an opt-in parameter admission at
the existing Verilator `--json-only` selected-`MODULE` boundary. First use
one bounded schema probe to identify how the installed Verilator represents
each elaborated top parameter and its constant value; do not infer this from
source text or assume a JSON field without checking the tool output. Extend
`PortEvidence` with the complete typed, resolved parameter name/value set,
including an explicit empty set. Compare that set with every authored
override and tool-selected default before named-profile admission; reject
unknown, nonconstant, duplicate or unrepresented parameters. The named SV
profiles currently allow no authored overrides, so their admitted values
must be verified defaults. The pinned Pico route can compare its 25 explicit
overrides with the same evidence. If the installed JSON omits a trustworthy
resolved value, reject parameterized selected tops until another tool-grounded
method is available. Parameter-free selected tops retain the empty set and
the same rendering; omitted/false compatibility routes do not call this
observer. VHDL named observers already require exact generic-name coverage
against their explicit override map, while the pinned real-core VHDL routes
retain their separate saved or selected generic evidence.

Clause (2) has separate complete-signature or pinned native/custom detection
and unsupported outcomes; clause (3) has explicit unified/distinct-role
receipts and records `two_memory` disagreements without counting RAMs. Those
finite results do not cure the clause-(1) parameter gap or prove general
hierarchy and alternate-revision coverage. This decision adds no gate or
checklist criterion. It makes no HDL, simulator, model or test claim.

# P2-A finite protocol recognition checkpoint

Risk: high cross-tool classification. The planned validation budget was one
selected-top tool observation and focused pure boundary controls, with syntax
and diff checks. The focused command also included the existing topology test,
which invoked one additional tiny Verilator and one GHDL observation. This was
an execution-budget deviation; no simulator build or runtime was performed.

The opt-in `unclassified` mode in the existing Verilator and GHDL port observers
extracts port names, directions and resolved widths without claiming a bus
protocol or assigning bus roles. `detect_observed_protocol` separately accepts
fresh, source-pinned evidence and recognizes only complete direction/width
signatures for the selected 32-bit **core-master** profiles:

| Profile | Classification |
| --- | --- |
| Eight-signal classic Wishbone master | `wishbone-classic` |
| Nineteen-signal AXI4-Lite master | `axi4-lite` |
| Eight-signal AHB-Lite master | `ahb-lite` |

An incomplete single signature and a custom or unrecognized pin vocabulary
remain `unknown`. Mixed bus vocabularies are `ambiguous`. A complete signature
with incorrect direction/width, or AXI burst/LAST pins on the Lite signature,
is `unsupported`. The classifier returns no connections, electrical claim,
or physical storage conclusion. The existing direct-plan validator rejects
`unclassified` as a Wishbone plan protocol.

One actual Verilator JSON observation identified the selected Wishbone top.
AXI4-Lite and AHB-Lite classifier controls use explicitly synthetic port
shapes, not independent HDL-tool observations. The already accepted GHDL
scalar/generic observer and topology checks cover separate VHDL behavior; the
new `unclassified` VHDL route was not independently executed here.

Focused validation: `python -m pytest -q tests/test_p2a_observed_protocol.py
tests/test_p2a_tool_observed_topology.py` passed 4 tests. Syntax and diff checks
are part of the commit preflight.

Frozen P2-A clause assessment:

1. Selected scalar SV/VHDL observation and generic/parameter resolution have
   bounded prior evidence, but general real-core records and hierarchy remain
   unproved in this protocol detector.
2. Detection is separate from mapping for the declared finite signatures, with
   unknown/ambiguous/unsupported outcomes and no Wishbone fallback. AXI/AHB
   signatures are pure controls and require actual selected-top observations.
3. Prior tool-observed role topology flags legacy `two_memory` disagreement
   without claiming physical backing; broader role evidence remains open.

P2-A stays **Open** under the unchanged frozen criterion. This checkpoint adds
no frozen checklist item or gate ID.

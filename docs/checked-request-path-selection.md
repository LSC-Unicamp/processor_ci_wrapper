# Checked request-path selection

The MCP Wrapper workflow records `request_path_count` as 1 or 2 only after
selected-top Verilator/GHDL port observation admits an exact supported Single
or Dual profile. It carries `second_request_path` through the exact binding
and rendered candidate, checks the candidate's emitted second-path form, and
uses `-DENABLE_SECOND_MEMORY` for a dual SystemVerilog compile. The VHDL
renderer uses the same count to emit its second port without a Verilog define.
The compile receipt records both the path count and whether the define was
used. An unknown or unsupported profile has no count and cannot select an
adapter through this workflow.

The public named AXI4-Lite, simple AXI4 and AHB routes pass their admitted
source-profile counts into generation. The pinned T02x and NEORV32 source and
role admissions, F03x checked binding, and typed VHDL binding likewise pass a
checked dual-path count. Generation rejects a conflict with authored
Single/Dual metadata before selecting the second-path form.

Pinned SV and VHDL overlays derive the count from their exact-hash wrapper
bytes: the primary request endpoint must be complete, and a second endpoint
must have its request, address, response-data and acknowledgment ports in the
expected directions. SV overlays must also agree with their
`ENABLE_SECOND_MEMORY` define. An authored Single/Dual label must agree with
the checked overlay ports. The source-bound routes compare their admitted
count with the overlay count. For other pinned overlays this establishes the
wrapper's external endpoint count, not a general source-to-port binding proof.

Unrestricted model and custom generation retain the legacy authored topology
for command compatibility; they have no equivalent checked request-path
receipt. `request_path_count` counts external request endpoints, not physical
RAM blocks. A test job chooses whether two endpoints share a responder or use
separate backing.

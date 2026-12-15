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

The public named AXI4-Lite, simple AXI4 and AHB route passes its admitted
source-profile count into generation. It rejects disagreement with authored
Single/Dual metadata before using the second-path render switch. Other
legacy public routes keep their compatibility behavior until they have
equivalent selected-top and binding evidence. `request_path_count` counts
external request endpoints; it does not count physical RAM blocks. A test job
chooses whether two endpoints share a responder or use separate backing.

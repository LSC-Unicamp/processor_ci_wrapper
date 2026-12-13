# T02x selected semantic admission

The true-only generated VHDL T02x read-only instruction route already pins
seven current source hashes and exact authored instruction/data associations.
Its preflight now also replays the saved original-top GHDL semantic observation
`p2a-t02x-ghdl-ports-2026-12-12.json`, SHA-256
`06d237afcbabfa23b85aef265ffafc40073594314245b7612a2d0b2589c0f40a`.
The replay checks the successful seven-source GHDL command and current bytes,
all 40 IEEE logic port names/directions/types/resolved widths, clock and reset,
four original-top integer generic defaults, and reviewed distinct instruction
and data role groups. Selected original-top generic overrides are rejected
because the saved observation used the entity defaults. Omitted and explicit
false routes do not enter this adapter.

The admitted CPU declaration is a fixture-specific `native/custom` profile.
The saved `PIPELINED_WISHBONE` generic belongs to the generated wrapper, so
it does not classify the CPU ports as Wishbone. GHDL observed types and widths;
source review supplies the role annotations. This check gives no electrical
protocol timing, physical RAM count, general VHDL observation, or other source
revision support. The frozen P2-A gate remains Open.

Risk: medium/high selected generation admission. Three directly implicated
pure tests passed after correcting the adapter's initial GHDL argv expectation
from three sources to the saved seven. Artifact byte drift, a swapped saved
instruction role with a recomputed test hash, and unobserved original-top
generic overrides all reject before rendering. No simulator or HDL tool ran.

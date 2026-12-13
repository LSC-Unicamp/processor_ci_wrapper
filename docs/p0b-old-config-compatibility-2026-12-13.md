# P0-B flat-config compatibility boundary

This checkpoint audits the five historical flat configs pinned by
`legacy-wrapper-effective-input-baseline.json` at RV-Bench commit
`bc479527debe00bee704f16a86b2ae739114adad`. The companion JSON records
the exact SHA-256 and field state for each historical blob. It reads the
historical revision, not the mutable workspace copy: the current NEORV32 and
T02x files already have different bytes. The frozen five-case baseline was a
read-only API command capture, not an executed wrapper or protocol pass.

## What the current code actually does

`main.py` reads the flat shape. Its generation path selects `interface_sv`
when present for SV, otherwise `interface`, and requires an object with
`bus_type` and `memory_interface`. If absent, it asks the model, up to three
times. It similarly selects `connections_sv` or `connections`, and asks the
model when no authored map is available. An authored `memory_interface` equal
to `Dual` sets the generator's `second_memory` flag. A non-`Dual` value maps
to false only after the interface object has passed the minimum shape check.
This is a generator branch choice, not evidence of the number of physical
backing memories. The root `two_memory` field does not drive that branch.

The five pinned blobs have no root `bus_type`, clock, reset, address-unit,
endianness, or byte-mask contract field. NEORV32, F03x, and T02x have the
authored nested `Custom`/`Dual` interface. Ibex and VexRiscv have no authored
interface and therefore need inferred metadata on the legacy generation
route. Only T02x has authored connections in this historical snapshot; its
three instruction-side write-related outputs are explicit JSON nulls. Those
nulls are authored states, not permission to choose output tie-offs without
reviewing the core and renderer semantics.

`core.neutral_input.resolve_wrapper_inputs` is a different path: it calls
the shared `load_core` on a versioned neutral document and rejects the flat
shape. Its synthetic compatibility test verifies 1.0/1.1/1.2 source order,
defaulted tool-option lists, and the 1.2-only wrapper-local generic field.
It does not establish that these five flat configs have neutral electrical
defaults. The Wrapper-local JSON codec gives `InterfaceSpec` ports a missing
`required=true` and `ConnectionPlan` bindings a missing
`operation=identity`; those are defaults for **versioned typed objects**, not
for old flat config fields. The newly added `--report-contract-v1` is opt-in
for model-free validation and does not make the three contracts shared.

## Next implementation boundary

Add one explicit flat-to-typed compatibility projection at the selected
generation boundary. Preserve the distinction between an absent interface,
an authored nested interface, and an authored connection value of null.
Carry `two_memory` as legacy metadata while physical backing remains
`unknown`; do not equate it with the observed instruction/data role count.
The projection should return field-level errors for malformed authored
`bus_type`/`memory_interface` or connection types, and an explicit
`requires_inference` result when the interface is absent. Only after that
source-grounded projection should electrical clock/reset polarity, address
units, endianness, mask lanes and controller ownership receive accepted
per-profile values. Shared consumer approval is still outstanding, so P0-B
remains Open.

Validation for this low-risk inventory: historical config hashes were
recomputed from the pinned Git tree, the companion JSON parsed, and
`git diff --check` passed. No HDL tool, model, or simulator ran.

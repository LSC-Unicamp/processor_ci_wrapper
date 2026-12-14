# Bounded public VexRiscv candidate promotion

Foundation: accepted Wrapper `41a1e28`. The default-off public
`build_wrapper(..., vexriscv_dual_simulation=...)` route stages one pinned
SIMULATION-only `VexRiscv.sv` candidate and replays the selected source,
tool, plan and endpoint pins before replacement. This checkpoint verifies
that finite promotion boundary without invoking the Scala generator, a
model, Verilator or a simulator.

The focused [public-route regression](../tests/test_p2c_vex_public_promotion.py)
started two jobs in different temporary roots, each with `known-good-wrapper`
at the destination. Both public calls promoted byte-identical candidates,
SHA-256 `af1499bc47f9de177a48ba4a9c47745db7d82923ae5cee4152602a5838547a22`.
Both input pin sets were unchanged before and after promotion. The exact
config, selected RTL and Verilator tool hashes matched the reviewed
`vexriscv_dual_admission` constants; the endpoint source was also hashed.
Each private staging directory was removed after promotion.

Two injected failures began with the same known-good destination. In one,
the staged candidate gained bytes immediately after its first digest. In
the other, the subsequent source read returned changed bytes while the
canonical source file itself stayed unchanged. The public route rejected
both before replacement, left the known-good bytes intact and cleaned the
private staging directory. The source-read injection tests the check's
response to byte drift without modifying the selected RV-Bench checkout.

One focused invocation passed:

```text
python -m pytest -q -s --tb=short tests/test_p2c_vex_public_promotion.py
3 passed in 0.87s
```

Current source pins: `main.py`
`88adf75c01189455ee66d615459f49d16b5c5728e4c592d05cc41fc7b2a740ac`,
fixed renderer
`6b429630353e42ed56c64f81a486113bd2b1d96937c06c9fbcfdd0a4bebd5051`,
direct plan
`fe4143ff1b2808d401d301a31ea0e5966fb276602ab290352d9e2ba2c99066fa`,
and endpoint
`d9fab606790b222f9716f1dfbf431799cfeebe604292a9c2715199f986c01a12`.
The selected config, generated RTL and Verilator executable hashes are
`0b93b78d9e513a3dc690a4b1ab4616cf1e240725966b4d42f13a3f72b9c05ce6`,
`465818cbe2ff15dce9fc73f1508b9513eb5eefdaa8700ed75757ca7001167b8f`
and `d74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9`.

This demonstrates reproducible candidate bytes and fail-closed promotion
for one source-pinned public Vex route under pure checks. It does not show
HDL compilation, response-aware Vex execution, external sink quiescence or
two independently validated public jobs. The existing frozen P2-C closure
remains the declared staged Wishbone Single profile; this new Vex evidence
does not extend that closure or close parent Phase 2. The checklist and
ledger were not changed.

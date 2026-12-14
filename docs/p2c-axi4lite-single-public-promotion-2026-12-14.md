# AXI4-Lite Single validated public promotion

Foundation: Wrapper `9702e8a` with the opt-in selected-adapter public hook
(`3f0f8c9`, `fa7aa5b`). This high-risk feature checkpoint exercises the
actual public `main.build_wrapper` route with source observation, source
preprocessing, generated wrapper rendering, the production-owned staged
write/read validator and atomic promotion. It does not mock any step.

```text
python -m pytest -q tests/test_p2c_axi4lite_single_public_promotion.py --basetemp=/tmp/wrapper-p2c-lite-public-repeat
2 passed in 11.37s
```

The selected inputs are exactly one pinned `fixture_core` source file per
language, the named `lite32-serial-okay-cancel-v1` AXI4-Lite Single profile,
19 explicit channel associations, `require_selected_p2b_binding=True` and
`selected_adapter_validate=True`. Each language ran **two serial jobs** in
separate output roots. The SV candidate SHA-256 was
`7b8afa4492c5d8009864ef557e079b3a78b57baa1e3f1133e621fa4b6c0fec7c`
in both jobs; VHDL was
`68490bd1f3ad7b4a547b5799a88a18ddd5b354d3b444a165359cf409f611d193`
in both jobs. A newline-only selected-source change preserved the first
known-good wrapper byte-for-byte in each language; no private candidate
directory remained. The source declaration remains otherwise unchanged, so
the production validator's exact source pin supplies the rejection.

Each successful public call runs the [staged HDL validator](p2c-axi4lite-single-validated-2026-12-14.md)
before promotion. Its independently measured SV and VHDL benches require a
delayed write response, a following delayed read response, checked payloads
and held response handshakes. The helper's direct focused checkpoint retains
its exact argv, first verdict and resource measurements. Validation outputs
from a successful public call live in its disposable staging directory and
are removed with that directory after promotion; the public repeat checks
the resulting candidate digest and successful verdict path.

This establishes P2-C's three unchanged clauses for these **two exact
selected AXI4-Lite Single fixtures**. It does not certify other Processor
sources, protocol corner cases, unprofiled opt-in generation, named Dual, or
P4-A. Parent Phase 2 remains subject to the other declared supported routes.
The frozen checklist and thirteen-gate denominator are unchanged.

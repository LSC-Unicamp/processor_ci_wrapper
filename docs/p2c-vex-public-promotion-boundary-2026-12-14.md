# P2-C boundary for the fixed VexRiscv Dual candidate

At accepted Wrapper `d32a06f`, the frozen P2-C row is already **Closed for the
declared staged typed SV Wishbone Single profile**. Its three clauses remain
unchanged. The new VexRiscv work does not extend that certified scope:
`core/vexriscv_dual_selected_renderer.py` returns a fixed simulation-only
candidate string, and its sole caller is the pure renderer test. Neither
`main.build_wrapper` nor `core.make_wrapper` selects it. There is therefore no
public Vex staged candidate, output digest, validation verdict, promotion, or
known-good preservation path to regress yet. A test of the private renderer
would repeat its existing association receipt without answering P2-C.

The current source pins are `main.py`
`c55f46da5581c02d4060347c50805acad6afc40f254d80b5dbcfe03067f5ebee`,
the fixed renderer
`6b429630353e42ed56c64f81a486113bd2b1d96937c06c9fbcfdd0a4bebd5051`,
its direct plan
`fe4143ff1b2808d401d301a31ea0e5966fb276602ab290352d9e2ba2c99066fa`,
and the endpoint
`d9fab606790b222f9716f1dfbf431799cfeebe604292a9c2715199f986c01a12`.
The selected config `VexRiscv.json` is
`0b93b78d9e513a3dc690a4b1ab4616cf1e240725966b4d42f13a3f72b9c05ce6`;
its one selected generated RTL file `VexRiscv.v` is
`465818cbe2ff15dce9fc73f1508b9513eb5eefdaa8700ed75757ca7001167b8f`
and has no Verilog include directive. The config also has a Scala
`pre_script` and source list: these are generator provenance, and a public
Vex job must say whether it executes that generator. Reusing the one-file
P2-C profile requires selecting the already generated, pinned RTL bytes
without silently rerunning the generator; otherwise the active dependency
closure includes the generator inputs and toolchain.

The smallest future P2-C proof for a **new, separately declared Vex profile**
follows the existing public staging pattern:

1. Add a default-off public selection restricted to the exact one-file Vex
   config/source, exact reviewed plan and endpoint, SIMULATION mode, two
   independent sink-quiescence attestations and explicit error-free sink
   policy. Reject generator execution, extra source files, includes, stale
   hashes and unsupported sink modes in this finite profile.
2. Render to a private same-filesystem candidate. Hash the config, selected
   RTL, endpoint and generated candidate before validation. Source-order and
   discovery records must remain separate even though this exact active RTL
   closure has one file. Check candidate/source path identity and bytes again
   after validation and immediately before `os.replace`.
3. Use a model-free, Vex-specific validator that connects both quiescence
   inputs to source-grounded sinks and records a bounded independent
   instruction/data response result. Reject a failed verdict, changed
   candidate or changed input while preserving a preexisting known-good
   destination. Repeat two successful jobs in separate roots with identical
   candidate digest, normalized tool commands and verdict. Preserve an
   adversarial failure receipt that leaves known-good bytes unchanged.

The existing `typed_sv_direct_validate=True` route cannot be reused as-is:
`main.py` requires an unprepared Wishbone **Single** config, a ten-port
`ConnectionPlan`, and one generated wrapper using the generic Single
template. Vex is a source-attributed **Dual** 27-port top with two endpoint
instances and required sink attestations. The existing Vex renderer's text
receipt establishes deterministic associations, but does not compile the
candidate or prove an external sink's quiescence. The current finite P2-C
closure remains valid for its declared Single profile; Vex and parent Phase 2
remain outside that closure until their separate public evidence exists.

This is a source-only boundary review. No test, HDL tool, simulator, model,
production file, frozen checklist, or ledger was changed.

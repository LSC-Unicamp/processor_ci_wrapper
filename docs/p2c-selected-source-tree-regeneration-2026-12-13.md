# P2-C selected source-tree regeneration checkpoint

This is one opt-in, unprepared SystemVerilog Wishbone Single profile under the
unchanged P2-C criteria. It uses the real `generate_wrapper` template, a fixed
explicit instance, real Verilator preprocessing, and the model-free staged
validator. The mock replaces only `generate_instance`, so no model response is
part of the evidence. The generated wrapper is checked against an exact digest
before promotion. The [saved run record](p2c-selected-source-tree-regeneration-2026-12-13.json)
retains the effective preprocessing, compile, and execution argv with return
codes and temporary paths.

The fixture selects `top.sv` and `selected/shared.vh`, which includes
`selected/nested/deep.vh`. `other/shared.vh` has the same basename but a
different macro value. The source-tree snapshot pins all four regular files,
including the unselected duplicate, and the private preprocessing path
resolved the selected value. Config SHA-256 is
`0397eb8332a663627f45523ffe2802107b2db043026d6cc8b52dcda3bfa072c9`.
The four source hashes and full argv are in the saved run record. Source and
config pins were unchanged after validation. The prior output was distinct.

The pure template render and the public regeneration both produced wrapper
SHA-256 `6f1c236beea8bef082c9f671b4c72ad2f8f236358f0a3f5d5beba2d6dd54e7cc`.
One resource-gated opt-in pytest invocation passed in 5.06 seconds: the
validator returned `status=pass`, `stage=runtime`, and `signature_found=true`;
its two compile/run subprocesses exited zero. The validator explicitly marked
this as **smoke-only** and did not claim protocol validation. GNU Time measured
5.33 seconds elapsed and 347,100 KiB peak process RSS; the fixture's retained
scratch files totaled 1,036,289 bytes. A separate source-only render followed
by `verilator --lint-only` passed before the heavy run. Three focused pure
controls, Python syntax, and diff checks passed. No model call or second heavy
simulation was made.

Execution pins: Wrapper base `829703f`; `/usr/bin/verilator` 5.054 SHA-256
`d74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9`;
`/usr/bin/verilator_bin` SHA-256
`bbfb523b6e1ad070f712201bfdc83c5ec4442a4246093ef11d72a41b4630f7c5`;
`main.py` `45ccac13b1c9aa84fedade893147d3dfe03c9fa2ec183af516de794fc7ddd917`;
`core/make_wrapper.py` `67009a01af54ca8f6e7e22699e2bf37a18d2bc711dae1e51b6a3eec007a57f81`;
`core/source_tree_integrity.py`
`b9e00825811395462e224df97081043d7b7f1550e15004491d0c33988f8a9c24`;
`templates/wrapper_sv.j2`
`dcec084933aec5fc3702c62f8e3cc2d21930a48ba5c4404b00bbb1751762a64e`.

## Frozen P2-C clause decision

1. **Ordered selection and closure:** established for this one literal in-tree
   include profile. Authored `top.sv` is separate from the private copied tree;
   the effective argv selects the private top and selected include directory.
   All four source bytes and config bytes were unchanged. General consumed
   include discovery is not established outside the opt-in literal subset.
2. **Input and candidate integrity:** established for this run. The config,
   complete private source tree, original tree, and exact candidate digest
   passed the existing rechecks before atomic replacement. The previously
   accepted mutation and sealed-candidate negatives retain their scope.
3. **Pinned regeneration and validation:** one direct template render and one
   public regeneration matched the pinned digest; the public staged validator
   passed its signature smoke. This is a new synthetic known-good fixture, not
   broad real-core or protocol qualification.

P2-C remains **Open** for other supported generation routes, nonliteral or
external includes, broader known-good reproduction, and timing gaps between
the final checks and replacement. The frozen checklist is unchanged.

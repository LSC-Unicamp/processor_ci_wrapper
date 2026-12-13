# P1-C public ACT per-case qualification — 2026-12-13

`scripts/p1c_act_qualify_case.py` is a new opt-in command for the four accepted, source-pinned saved ACT executions: `I-sw-00` (T03) and `I-beq-00`, `I-jal-00`, `I-jalr-00` (T06). It leaves the existing ACT capture and Wrapper validator commands and default statuses unchanged. One invocation reads **one** receipt, verifies its exact case identity and both recorded compiler/run stages, then invokes that case's independent saved oracle against its pinned ACT package, assembly, Sail result, source manifest and receipt. The output is a versioned `p1c-act-per-case-qualification/v1` report with `directed`, `failed`, or `unsupported` status, first failure, source-bound oracle result, receipt SHA-256, and the compiler/run argv, return codes and output hashes. The old validator's signature result is always labeled `smoke_only` separately.

For example, from this repository root:

```sh
python scripts/p1c_act_qualify_case.py \
  --case I-sw-00 \
  --receipt docs/p1c-act-I-sw-00-seeded-baseline-a-2026-12-13.json.gz \
  --output /tmp/p1c-I-sw-00-qualification.json
```

The default ACT package/reference root is the selected local `processor_ci_tests` checkout; `--tests-root` can point at another checkout with identical pinned bytes. The command creates the report exclusively and refuses to replace an existing result. Its exit status is 0 for directed, 1 for failed, and 2 for unsupported.

The four saved cases pass the new command's pure qualification. The I-sw oracle checks three independent assembly/Sail store anchors plus all 1,087 source-bounded Sail body PCs and 97 body stores, all accepted response data, masked final RAM, RVFI stores, full Sail signature and tohost. Each T06 oracle checks the full source-bounded Sail body PC sequence and package instruction words, then the same response/final replay; platform setup/trap and exit tails are explicitly outside the PC equality claim. Three focused pure tests passed: all four complete compiler/run receipts, wrong-case selection, a source-valid but wrong I-beq branch path, unsupported I-lw, a missing receipt, and exclusive report creation. Syntax and diff checks passed; no HDL build or model call was needed for this integration.

The current command intentionally does not run a new ACT case. Other T01–T09 cases remain `unsupported` until their own independently reviewed event/final-state oracle and pinned receipt are admitted; this command does not infer a pass from signature or from a private runner's completion label. P1-C's remaining workload breadth, live public per-case execution, and frozen gate closure remain open.

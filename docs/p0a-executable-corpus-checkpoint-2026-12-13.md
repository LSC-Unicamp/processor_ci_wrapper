# P0-A executable corpus checkpoint — 2026-12-13

The replay command is:

```sh
python scripts/p0a_executable_corpus.py \
  --rv-bench-root /home/gabcro/Code/Processor_CI/RV-Bench \
  --report docs/p0a-executable-corpus-checkpoint-2026-12-13.json
```

It checks the historical RV-Bench revision `bc479527debe00bee704f16a86b2ae739114adad`, the Ibex and F03x source revisions, and the Wrapper tool submodule revision before execution. It reconstructs the historical flat configs in a disposable worktree, selects the pinned overlay wrappers, and calls the existing public model-free validation paths. The F03x source uses a disposable local clone because its validator requires an internal `.git` directory; a linked worktree fails that preparation check. Resource gates require 12 GiB MemAvailable and 4 GiB free in `/tmp`; the jobs run serially with a 120-second outer cap. The Verilator invocation contains no parallel `-j` option. No model, synthetic generated wrapper, or ISA test was run.

| Case | Selection and authored topology | Result | Executed time | Source and wrapper evidence |
| --- | --- | --- | ---: | --- |
| Ibex SV | Selected overlay; flat config says `two_memory=true` | Signature smoke pass; 284 trace-consistent transactions; directed workload unknown | 9.334 s | Source `19592a1f…`; config SHA `4bd90ca5…`; wrapper SHA `795a51ea…` |
| F03x VHDL | Selected overlay; flat config says `two_memory=false`, while `interface.memory_interface=Dual` | Signature smoke pass; directed workload unknown | 0.500 s | Source `c8d82f8b…`; config SHA `35a38a22…`; wrapper SHA `a7c6dec6…` |

The machine-readable checkpoint retains the exact effective Ibex Verilator compile and run argv, all observed F03x GHDL analysis/elaboration/run argv, pre/post source hashes, the common memory-image SHA `5adad510…`, raw report hashes, runtime-output hashes, result levels, and launch resource measurements. The saved paths to disposable build directories are execution records; a replay creates new paths. The F03x first preparation attempt stopped before HDL work because the initial linked worktree had a `.git` file, rather than the validator-required directory. The corrected local-clone run is the only F03x compile/run.

Both outcomes remain **signature-smoke-only**. They do not establish Wishbone, AHB, AXI/AXI-Lite protocol behavior, actual role topology, or ISA correctness. They are two selected-overlay cases, not generated-wrapper cases. Their signature passes are not completed wrong final states. The original frozen P0-A criterion still requires representative protocol/topology/language breadth and a real completed wrong-state failure with a matched first architectural divergence. The existing bounded CV32E40S timeout and retirement evidence stays classified separately; this corpus adds no such failure qualification.

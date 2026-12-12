# NEORV32 frozen-input job reconstruction

Foundation `757a599`. This executes a **new reconstruction** from the
frozen Wrapper commit and captured inputs. It does not change the historical
`legacy-wrapper-effective-input-baseline.json` record, which remains
`commands_executed=false` with no saved historical run result. It also does
not compare equal jobs: the selected development profile deliberately has a
different config, wrapper and source-library split.

The source-only preflight pinned the frozen capture SHA-256
`b0695f1272aa00d13c94a682bea410d2b6e2cda9dcb62a9af1229e7b3df04567`,
old Wrapper commit `08a375a01f5bae55442b28b098823535ec9d739f`,
preselection config fixture SHA
`ad10a5c0ee6c4495931137c37816c0008f761fe711fd376cab870f9f68bafc87`,
historical overlay SHA
`6ed1b6fda1278c3afea808fa2c7b697e90ed8554a1426a1028209cd0fe6c102b`,
and the same 20 external CPU source paths/bytes at checkout
`352535060d629fe2d268020e85b7959b83774581`. It checked six archived
old Wrapper source blobs, including the validator and VHDL harness/memory,
before launch. The accepted selected executed receipt was separately pinned
at SHA `529f43df55aa0d394a12eefacd483e8874be3dc66c1e2b08a37e51d572d2f011`.

One private `git archive` of the old Wrapper commit supplied the old
`core.hdl_process.validate_wrapper_simulation` and harness files. The
reconstruction called that API with the captured ordered 20 sources,
historical overlay, `second_memory=True` from the captured Dual interface,
VHDL-2008, no caller flags, no generic overrides, and no explicit work-library
forwarding. The test normalized only private build/memory paths and proved
each executed argv exactly matched the corresponding frozen captured command.
No generation or model inference ran. The test required at least 12 GiB
MemAvailable and 4 GiB free `/tmp` before the sole GHDL job.

The new job stopped at the **first concrete mismatch**:

```text
neorv32_cpu_decompressor.vhd:18:9:error: cannot find resource library "neorv32"
```

The combined `ghdl -i --std=08 --work=work` import of 20 CPU sources,
historical overlay, memory and harness returned 0. The subsequent
`ghdl -m --std=08 --work=work verification_tb` returned 1 at that source
line. The old validator classified it as `compile_error` in stage `compile`;
there was no `-r` runtime, signature or CPU response. Overall reconstruction
script elapsed 0.11 seconds at 23,456 KiB peak process RSS. The test's final
private files totaled 542,396 bytes; that retained size is not a full
peak-scratch measurement.

The exact executed command arrays, source/input hashes, return codes,
stderr and structured result are preserved in
`p4c-neorv32-old-job-reconstruction-2026-12-12.json`, SHA-256
`8d5ddc4c609cd5fc91cd32622e4d8fd67b24c3eaa0e9050dd5acae6da797e51a`.
The one source-only preflight and the later saved-receipt replay both pass;
the opt-in GHDL test passed by confirming this negative boundary. The raw
private root is `/tmp/wrapper-p4c-neorv32-old-reconstruction-run`.

The current selected public job separately executed four GHDL stages:
CPU sources in `neorv32`, generated wrapper/harness in `work`, then
elaboration and signature-smoke runtime, all with zero return codes. The
comparison now establishes a reproducible *old-input library failure* and a
passing selected smoke job with the same 20 CPU source bytes. It cannot
attribute the entire outcome difference solely to the library split because
the selected config adds 47 authored generic actuals and 13 connections,
and its generated wrapper differs from the historical overlay. A narrower
causal experiment would hold the wrapper/config constant while varying only
the import library; it would be a new counterfactual, not the frozen job.
P4-C and CFG-02 remain Open under the original criteria.

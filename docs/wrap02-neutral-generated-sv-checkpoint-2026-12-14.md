# WRAP-02 neutral generated SV checkpoint

The public generation command has a default-off `--neutral-generation` route:

```text
python main.py -c FLAT_CONFIG_DIR -p CORE -P SOURCE_ROOT -o OUTPUT_DIR \
  --neutral-generation --neutral-core-config NEUTRAL_CORE_JSON
```

This first production consumer accepts deterministic SystemVerilog Wishbone Single jobs. The flat document still supplies authored bus and port associations. Before staging, the neutral `EffectiveJob` must match its config key, source checkout revision, ordered source paths, top, include directories and split frontend flags/defines in the flat document. Prepared/alternate sources, design selections and other bus topologies fail closed. The renderer receives the effective job's selected source, include and tool inputs. It rejects a discovered/reordered simulation source list rather than silently extending that job.

The staged wrapper runs through the existing model-free validator with the effective job's backend, timeout, cycle budget and program image. The opt-in stdout record pins job/source digests, input bytes, selected policy, frontend executable, exact executed subprocess commands, validation verdict and promoted wrapper SHA-256. The flat command and output behavior are unchanged when the flag is omitted. The new route rechecks the neutral config, selected flat inputs, frontend executable, include tree, source checkout revision and staged candidate before promotion.

The focused test generated identical wrapper bytes through legacy and neutral routes, checked the neutral policy arguments, and rejected three source/top/flag disagreements before staging while retaining a known-good output. A separate candidate mutation check rejected promotion. The directly implicated focused suite passed **32 tests and 18 subtests**; the typed VHDL and strict-bus route suite separately passed **39 tests and 29 subtests**. A public CLI run on a temporary Git-pinned synthetic Wishbone core passed one real Verilator signature job: two executed commands, `status=pass`, `stage=runtime`, `signature_found=true`, and promoted wrapper SHA-256 `6f25c5879f2961e20f4904ad653a20941a88a6c53b39a9a5a6f2d41238e089a3`.

This is a bounded production generation migration, not a WRAP-02 or CFG-02 closure. The real CLI job is synthetic signature smoke; the selected real-core generated SV/VHDL jobs, prepared source deltas, VHDL libraries/generics, response-aware comparison and frozen historical final-job equality remain outside this route. The frozen checklist and gate denominator are unchanged.

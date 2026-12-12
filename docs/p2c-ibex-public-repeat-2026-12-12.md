# Ibex public candidate repeat

The frozen P2-C criterion asks for pinned known-good wrappers to regenerate and
validate reproducibly. The prior F03x repeat covers a VHDL typed route; the
accepted Ibex public selected-overlay job and model-free `--validate` job were
each observed once. This check adds two serial, independent public generation
jobs for the same non-F03x known-good Ibex SV overlay. Both used real Verilator
preprocessing and the model-free staged validator; no model call was made.

The test pinned the flat config SHA-256
`4bd90ca5fcb2b824fa41ce89616d113f8dcf261daa4e0c873edca06c55b12216`,
selected overlay SHA-256
`795a51ea66647b20ce0085e3a9958bb956b1037ac1b61a5702a548608e216021`,
Ibex core HEAD `19592a1fc7ba7e85427906cd4d86b8356b91a45d`, 58 ordered
unique selected sources with individual before/after hashes, and Verilator
`5.054`. Private build/output roots kept the jobs separate. Each validation
command had a 120-second cap; the runner preflight required 12 GiB available
memory and 4 GiB free `/tmp` before each job.

The [raw checkpoint](p2c-ibex-public-repeat-checkpoint.json) records each
exact 122-argument Verilator compile argv, runtime argv, cwd, return code,
candidate SHA, structured result, elapsed time and scratch bytes. Normalizing
only each private job root and random candidate directory gives equal compile
and runtime argv. Both jobs returned zero for compile and runtime, promoted the
pinned overlay bytes, and reported `pass`, `runtime`, `signature_found=true`,
`smoke_only=true`. The two jobs took 19.264 and 19.284 seconds, with 6,684,796
scratch bytes each. The outer `python -m pytest` invocation passed one opt-in
test in 38.74 seconds with 374,948 KiB peak process RSS. A pure invocation
without the opt-in environment variable skipped the real test. Syntax and diff
checks passed.

This is one known-good selected profile, with copied reviewed overlay bytes
and a signature smoke validator. It does not prove deterministic model output,
full consumed-header closure, protocol or ISA correctness, arbitrary Ibex
configs, or P2-C closure across the supported scope. The exact preprocessing
argv was not independently captured in this pair; the validation compile and
runtime argv are saved, while the selected source hashes and public route are
pinned. The production source and RV-Bench inputs were unchanged.

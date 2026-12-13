# P2-C typed SV direct two-job repeat

This checkpoint exercises the public opt-in one-file, no-include
`typed_sv_direct` Wishbone Single route from accepted Wrapper `a4e2542`. It
uses a fixed explicit ten-port typed plan and a synthetic core that holds one
write to address `0x3c` with data `5` until ACK. No model response or copied
overlay is involved. Each job independently observes the ports with Verilator
JSON, renders the checked instance, lints and promotes the generated wrapper,
then runs the model-free validator. The validator is run **after** public
promotion; this test does not make runtime validation a promotion gate.

Both jobs used the same pinned inputs in separate config/source/output/build
roots. Source SHA-256 was
`7a16706579f75ac319a5d1ba7b3549df5e175293007ad0840e103e28dc5de4fc`,
config SHA-256 was
`e8751bbeff86d6e5e1de43787f674105933402f0cd101f6d2af57444e4957d25`,
canonical `ConnectionPlan` JSON SHA-256 was
`c630b8e34adc78f1b34b5f1b8c17b93384a2836ea56404062f24d71cdf1cbc9a`,
and both generated wrappers matched the predeclared SHA-256
`4a2f115a3d1fec05c370c1de4926d1d287238907b719b2e71744ef95e8e72043`.
Source and config bytes still matched their pins after each validation.

The [raw checkpoint](p2c-typed-sv-direct-repeat-2026-12-13.json) retains all
eight exact argv lists, working directories, normalized argv lists and return
codes. Only private job roots, `.wrapper-typed-sv-*` directories and
`verilator-port-evidence-*` directories were normalized; the resulting four
commands per job match in order and bytes. Verilator 5.054 was pinned. Each
job returned `status=pass`, `stage=runtime`, `signature_found=true`, and
`smoke_only=true`; the validator says explicitly that this is not protocol
validation. Elapsed job times were 5.013 and 4.952 seconds, and retained
scratch bytes were 1,035,102 for each job. The outer GNU Time invocation
measured 10.36 seconds and 347,488 KiB peak process RSS.

The first pytest invocation stopped before any HDL job because the test
helper omitted creation of its job root. After adding `root.mkdir()`, one
invocation performed the two authorized serial jobs and passed. The prior
error consumed zero Verilator observation, lint, compile or simulator calls.
The resource gate checked at least 12 GiB `MemAvailable` and 4 GiB free
`/tmp` before each job. Syntax, JSON parse and diff checks passed.

The one-file source boundary and repeatability now support all three P2-C
clauses **for this selected profile**, subject to the frozen row's meaning of
candidate verification. The public route checks the candidate digest and
lints before promotion, while runtime validation is separate and later. A
runtime failure could therefore leave a promoted but unvalidated wrapper.
Other legacy, include-bearing, VHDL and overlay profiles do not acquire this
one-file proof. P2-C remains Open pending a supervisor decision on the
promotion boundary and declared supported scope; the frozen checklist is
unchanged.

Execution identity: accepted Wrapper `a4e2542`, `/usr/bin/verilator` SHA-256
`d74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9`,
`/usr/bin/verilator_bin`
`bbfb523b6e1ad070f712201bfdc83c5ec4442a4246093ef11d72a41b4630f7c5`,
`main.py` `6f7a4b477177501038bc39bdf5c82d70c2a6547c9005d0712204ac07b0547ba1`,
`core/checked_sv_instance.py`
`942d093cdafc3d8099c19038ac64159ecbdbbe009eb5033d43247b89c2a441db`,
`core/interface_plan.py`
`dd920a77cc31d1832e0fb914bc9031f56f9347ea36e6334953d27d0ce3f157a2`,
and `templates/wrapper_sv.j2`
`dcec084933aec5fc3702c62f8e3cc2d21930a48ba5c4404b00bbb1751762a64e`.

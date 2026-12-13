# P2-C typed SV direct staged validation

This default-off public Python option, `typed_sv_direct_validate=True`, validates
the private `typed_sv_direct` candidate before `os.replace`. It accepts only a
model-free validator `pass` at the runtime stage with a trusted signature. The
candidate, selected regular source and parsed config bytes are pinned before
validation and checked again afterward, including when validation raises. A
rejected candidate leaves the previous output untouched. The omitted option
keeps the established route and commands.

The [raw two-job receipt](p2c-typed-staged-validation-2026-12-13.json) records
exact argv, cwd, return code, normalized argv and SHA-256 inputs and outputs.
The positive job promoted wrapper SHA-256
`4a2f115a3d1fec05c370c1de4926d1d287238907b719b2e71744ef95e8e72043`
after `pass/runtime/signature_found=true`. The second job changed only the
core's write data from 5 to 6, using source SHA-256
`1223870d83155e1a37971fd0e15c9c4438f47bbb445225d3b13f03846bef7c87`.
Its compile and run succeeded, the validator returned
`signature_missing/signature`, and the seeded prior wrapper SHA-256 stayed
`de97c40e51f074bde69cb1f1a1009c140c09a5c4201404704808f6ad24b0b849`.
Both jobs used config SHA-256
`e8751bbeff86d6e5e1de43787f674105933402f0cd101f6d2af57444e4957d25`
and canonical plan SHA-256
`c630b8e34adc78f1b34b5f1b8c17b93384a2836ea56404062f24d71cdf1cbc9a`.

The focused pytest passed, one test with one historical repeat deselected, in
10.12 seconds. The outer GNU Time invocation took 10.40 seconds and reported
349,228 KiB peak RSS. Job elapsed times were 4.994 and 4.958 seconds. The
receipt includes four successful subprocess commands per job: Verilator JSON
port observation, candidate lint, validator compile, and validator run. The
12 GiB available-memory and 4 GiB free-`/tmp` gates and pinned Verilator
5.054 version passed before each job. Retained file bytes were 5,733 and
5,752; temporary build files had already been removed, so these figures are
not peak scratch usage. The test now samples scratch after subprocess calls
for a future integrated run; that additional measurement was not used to
claim this result. Syntax and diff checks passed.

This proves candidate validation gates promotion for one selected synthetic
Wishbone Single SV profile. The passing result is signature smoke, not
protocol or ISA validation. The route still rejects include directives and
does not cover legacy generation, VHDL, overlays, model-selected plans or
arbitrary source sets. There remains a timing window between the last digest
check and `os.replace`; changes within that window are not prevented. P2-C
closure across the declared supported scope remains a supervisor decision
under the frozen three clauses.

Execution identity: Wrapper base `73017d155e3249464d1af507e095b3c544686e75`,
`main.py` after this change
`f6ff6433219fe29192d5dbffe00e8adf94065d50ae6960826c8456acf8a8125e`,
`core/checked_sv_instance.py`
`a215c79ee33b6bfcb79609c819a06e26d4f86f95c11b08f02af4434191056624`,
`core/interface_plan.py`
`1f3289bc3ce89acd002e0a139a16b6f166b1ba127e4577f201c3e2ccc3505182`,
`core/hdl_process.py`
`475dfaac3201f10cfbff9021fab30137bed85f563101e875bea5735d1aee8ae8`,
`templates/wrapper_sv.j2`
`dcec084933aec5fc3702c62f8e3cc2d21930a48ba5c4404b00bbb1751762a64e`,
`/usr/bin/verilator`
`d74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9`,
and `/usr/bin/verilator_bin`
`bbfb523b6e1ad070f712201bfdc83c5ec4442a4246093ef11d72a41b4630f7c5`.

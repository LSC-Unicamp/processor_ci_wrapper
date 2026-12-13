# P1-D per-case image snapshot checkpoint

The opt-in `run_per_test_validation` path previously gave each testcase its
own build directory, timeout and cycle limit, but forwarded the caller's
instruction/data image paths unchanged. An earlier case or concurrent writer
could alter an image before a later case read it. The runner now reads every
declared image before invoking the first validator, then stages distinct
`instruction.hex` and optional `data.hex` byte copies under each case's build
directory. The validator receives those case-specific paths. Whole-batch
input validation still precedes build creation, and the runner still returns
each validator result object without changing its status.

The focused pure regression mutates the shared caller instruction and data
images during the first validator call. Both staged cases retain the original
bytes at distinct paths. Existing tests were updated to inspect the staged
paths and bytes. Focused mocked checks passed: 5 per-case tests with 7
subtests, and 2 VHDL forwarding tests with 9 subtests. Python syntax and diff
checks passed. The directly implicated real SV smoke/missing test and VHDL
same-plan RTL-mutant test then passed together (2 tests in 9.87 s, end-to-end
10.12 s, peak process RSS 347,524 KiB). Their successful outcomes retain
their prior limits: SV signature success is smoke only, while the VHDL mutant
fails the expected directed address oracle. Launch preflight observed
`20,041,140 KiB` MemAvailable and `14,821,203,968` free bytes in `/tmp`.

Foundation commit was `194204e`. This is one input-isolation correction for
frozen P1-D clause (2). The snapshot does not make an independently mutable
build directory tamper proof, prove all case workload results, or close the
remaining strict define/warning review and real-core SV/VHDL behavioral
parity. P1-D remains Open. The frozen checklist and ledger were not edited.

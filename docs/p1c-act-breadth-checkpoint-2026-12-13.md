# P1-C ACT workload breadth checkpoint — 2026-12-13

The reusable runner `scripts/p1c_cv32e40s_act_breadth.py` pins the repaired C
CV32E40S wrapper, core, RV-Bench checkout, Wrapper submodule, and seven ACT4
packages. The manifest records each package and generated 524288-byte image
hash, completion address, and frozen T03–T06 mapping. It currently lists
I-sw, I-lw, I-sb, I-sh, I-beq, I-jal and I-jalr. These names identify
available source packages; they are **not** runtime passes.

`--preflight` passed for all seven packages against isolated RV-Bench
`bc479527` and Wrapper submodule `38ce1b65`, with the pinned core checkout at
`9d9cae78`. The current RV-Bench main checkout is at another revision, so
calling the historical passive harness there directly fails its checkout pin.
The isolated checkout preserves the original accepted source. No production
wrapper or frozen checklist was edited.

For each selected case, the runner creates a separate temporary build and
reconstructs the accepted C shared-memory harness with that case's exact
image and tohost target. Its private monitor captures every CORE and DATA
request/ACK edge with address, write flag, byte mask, write data and returned
read data; ordered RVFI retirements and retired memory writes; final GPRs,
tohost word and every written memory word. It retains the exact HDL argv,
tool outputs and resource measurements in a compressed report. A completed
tohost value of one receives `captured_completion`; `qualified` remains false
until an independent expected event sequence and final-state comparison is
reviewed for the case. A missing completion or compile/run failure cannot be
called a workload pass.

One coordinated `I-sw-00` build/run completed. The exact invocation was
`python scripts/p1c_cv32e40s_act_breadth.py --bench-root
/tmp/rv-bench-p1c-act-breadth --case I-sw-00 --output
docs/p1c-act-I-sw-00-2026-12-13.json.gz`. Its compiled Verilator command and
runtime argv are retained in the [parsed report](p1c-act-I-sw-00-2026-12-13.json.gz)
(SHA-256 `29b520a0f0bb3b344195ad1903cec8da934b6f8765820e7cabe408a01ac2e055`,
50,260 bytes); the [raw stdout](p1c-act-I-sw-00-2026-12-13.json.stdout.gz)
(SHA-256 `7a01db63b21b5685f384eb79bf3fed8057ed3022d1a92f8e7325b393fa27509f`,
55,978 bytes) retains every edge and retirement line. Build and run returned
zero in 15.649 and 0.039 seconds respectively; the outer command took 17.14
seconds at 346,480 KiB peak RSS. The run recorded 1,825 RVFI retirements,
2,121 CORE and 531 DATA request/ACK edges, 164 DATA writes and matching 164
ordered RVFI retired writes, plus 112 final written words. Tohost reached one
at half-cycle 4,576 and the validator passed.

The first unsupported address is a DATA write at edge tick 1,862 to
`0x10000000`, value `0x0000000A`. Fifty-two accepted DATA writes are above the
declared 524,288-byte RAM. The private shared-memory model indexes
`address[18:2]`, so these writes silently alias low RAM; the first maps to
word zero, whose final value is ten. A pure replay of all DATA write masks
matches all 112 final words **only under that modulo mapping**. This is a
bounded ACT completion and bus/RVFI consistency diagnostic, not a qualified
T03 memory result. The raw register-file snapshot is 38-bit ECC storage;
the architectural 32-bit data occupy its low 32 bits in the pinned source.
The report preserves the raw cells and does not silently present them as
architectural GPR values. No other ACT package has been executed in this lane.

T01/T02/T07/T08/T09 require distinct reset, relocation, delayed response,
seeded stalls and physical topology stimuli. P1-C remains Open under the
original criterion.

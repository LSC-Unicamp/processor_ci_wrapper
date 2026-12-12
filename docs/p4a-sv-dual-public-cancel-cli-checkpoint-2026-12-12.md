# Public SV Dual bundled-sink validation checkpoint

Foundation `6cf791f555782e1aa70511b9ea4c7b01a89ba3be`. The model-free
`main.py --validate` route now accepts an explicit
`--sv-dual-bundled-sink-contract` switch. It requires an existing SV wrapper,
`--second-memory`, at least one RTL source, no caller include directory, and
only a positive numeric bundled Memory ACK-delay flag. Omission keeps the
previous validator arguments and output. The switch is rejected on the
generation route.

The selected validator checks both wrapper adapter role/ACK/error bindings,
then verifies the exact Memory, verification top, and AXI4-Lite adapter source
hashes. It compiles a private copy of those checked bytes. Caller macro and
response-file selection and unaudited source includes remain rejected by the
earlier bundled-sink guard. External sinks remain outside this contract.

One public CLI invocation on the selected generated 32-bit SV Dual fixture
passed. The exact argv, fixture and production hashes, JSON result, elapsed
time, and peak process RSS are in the adjacent receipt. The job used delayed
bundled Memory ACKs with `ACK_DELAY_CYCLES=3`; the result contains
`DUAL_PROCESSOR_DONE core=1/1/1 data=1/1/1`, one accepted DATA signature
write at address `0x3c` with select `0xf`, and validator status `pass` with
`smoke_only=true`. Wall time was 5.10 s and peak RSS was 346,588 KiB.
This proves the selected public route can reach and compile the pinned sink
and adapter bytes and complete this fixture. It does not establish general
AXI4-Lite protocol behavior, arbitrary source include closure, cancellation
after a new request, or external responder safety.

The new pure CLI route test passed, including omitted-mode forwarding and
invalid selection rejection. Existing tests that pin `main.py` or
`core/hdl_process.py` hashes will need exact source-pin requalification after
integration; their behavioral oracles were not changed here.

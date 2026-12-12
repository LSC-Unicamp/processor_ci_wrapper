# Current source pin requalification

Foundation `b359318` added a selected SV dual cancellable Memory profile.
Its follow-up `be55909` restricted caller macro selection and included-header
ambiguity in the model-free validator.
This checkpoint updates live test source SHA-256 literals for `main.py`,
`core/hdl_process.py`, `internal/memory.sv`, and
`internal/verification_top.sv`, plus directly dependent current test-file
hashes. Historical raw-run and checkpoint hashes retain their original bytes.

The selected sink behavior is covered by its own accepted fixture. This pin
change does not broaden that behavior. The new Memory cancellation parameter
is default-off, and a separate existing 64-bit Memory smoke is used to check
that older default profile after this source change.

The final current source SHA-256 values are:

| Source | SHA-256 |
| --- | --- |
| `main.py` | `8851b66e2fb9ce1a1723a41c63e297e88a513e61f7b4c5fafe4f3d903077a295` |
| `core/hdl_process.py` | `b37da2fa596a805e09b78e6ff63b4a0d366c5ba2bd3df11f01c7fbf2be0925c8` |
| `internal/memory.sv` | `eb742c59324e1ac6435ce8bc1cea5055eb83f79a443f65b7293c5fd82bc2ad4a` |
| `internal/verification_top.sv` | `3b86c2f115d5dfde03dd95c5989a10554881880dcd501fa625810c685eb389bb` |

Only 26 current test files changed. The direct and dependent file hash
inventory checked 75 references without a mismatch. Focused pure runs passed
10 tests with 10 subtests, then 49 tests with 12 subtests, then four tests for
the T02x/SV dual validator pins. One resource-gated legacy 64-bit Memory
Verilator compile and two short fixture runs passed the frozen normal oracle;
the focused pytest reported one pass in 4.16 seconds and the outer process
peak RSS was 347,124 KiB. The selected cancellable SV dual public validator
run is separately accepted at `be55909`; this checkpoint did not repeat it.

No GHDL, generated SV/VHDL wrapper or public opt-in active fixtures were
rerun here. Their current pin assertions are requalified statically, while
their saved historical execution records remain historical. This change
does not establish general SV/VHDL protocol behavior or close P2-C/P4-A.

# P1-B finite SV DATA width admission

The public SV validator previously accepted every positive multiple of 32 as
`data_memory_width`, although only 32-bit roles and the guarded 64-bit DATA
profile have reviewed interface and responder evidence. This source-only
correction rejects 96-bit and wider multiples before creating a build
directory. The existing VHDL 32-bit-only error path, omitted/default SV
32-bit path and explicit SV 64-bit declaration guard remain unchanged.

The focused pure test passed **3 cases**. It rejects 96 and 128 before build,
then reaches the same mocked compile boundary for omitted and explicit 32-bit
selection and for the accepted 64-bit fixture. Both 32-bit commands retain
`-DRVBENCH_DATA_MEM_WIDTH=32`; the 64-bit command retains
`-DRVBENCH_DATA_MEM_WIDTH=64`. The existing negative 32/64 port-width checks
also pass. Python syntax and diff checks are clean. No HDL compiler or
simulator was run for this increment.

This makes the public supported-width boundary explicit; it does not add a
converter, real 64-bit CPU profile, or physical Dual-shared memory. The
accepted SV 64-bit sliding-window tests remain responder-level evidence,
while selected real 32-bit Single and Dual backing runs remain separate.
P1-B closure still requires coordinator review of the frozen topology
dependency and the supported-profile inventory; neither the checklist nor
its criteria changed here.

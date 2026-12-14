# Aquila first native instruction response

Foundation: Wrapper `db57766`. This one-build/one-run feasibility check used
the existing [27-source Aquila JSON receipt](p2a-aquila-json-observation-2026-12-14.json)
(SHA-256 `65bd621e09d2e03f591ebb6ee3d8e6e57aa14980ea5bc1ca35f8d3f8662a0c90`).
All copied source hashes, including patched `aquila_top.v` SHA-256
`b758c16bfcd84c9dbaddf10564e04f5fe22bed6f9ad8fb27acc47e0afd2096d2`,
and `/usr/bin/verilator` SHA-256
`d74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9`
matched before the build. The private source copy was unchanged afterward.
The [focused testbench](../tests/fixtures/p2a_aquila_first_fetch_tb.sv)
has SHA-256 `83a6eae11513edb0bf6ddd41b52d211a6c824083a2286261dd6d49742f266972`.

Resource preflight: 14,835,298,304 bytes MemAvailable and 8,038,789,120
bytes free in `/tmp`, above the 12 GiB/4 GiB launch gates. The separate
build root was `/tmp/p2a-aquila-first-fetch-aln8n_dl`. The sole compile
invoked `/usr/bin/verilator --binary --timing -j 1 --Mdir
/tmp/p2a-aquila-first-fetch-aln8n_dl/obj_dir --top-module
p2a_aquila_first_fetch_tb -DSIMULATION -Wno-fatal`, followed by the two
private include roots, all 27 copied source paths in the accepted receipt's
exact order, and the testbench path. It exited 0 in 5.683 s at 399,080 KiB
peak process RSS. The sole short run invoked
`/tmp/p2a-aquila-first-fetch-aln8n_dl/obj_dir/Vp2a_aquila_first_fetch_tb`,
exited 0 in 0.017 s at 4,120 KiB peak RSS, and finished at 795 ns. The
private root contained 33 files totaling 1,708,069 bytes after the run.
Each subprocess had a 90-second cap; neither reached it.

The independent testbench held reset through five clock edges, drove a
repeated 32-bit NOP (`0x00000013`) across the 256-bit instruction input, and
returned one `M_IMEM_done_i` pulse only after sampling a strobe. Its raw
stdout reported:

```text
AQUILA_IMEM_REQUEST cycle=6 address=00000000
AQUILA_IMEM_RESPONSE cycle=7 address=00000000 data=00000013
AQUILA_IMEM_ADVANCE cycle=8 address=00000004
AQUILA_FIRST_FETCH_RESULT requests=1 responses=1 advanced=1 first=00000000
```

Compile stdout/stderr SHA-256 values are
`3838a31bf4a9e9d29d4a49cdc40632d66bfe17099c968d1589d3d9441c521011`
and `46b9601b218c5040728997b6cb111bc7b68c3c26a03b145bd1319472893892bc`;
run stdout/stderr SHA-256 values are
`46fcc51e9ab4fce5b9a92e1296435072f46149c0c95433bb5cc96156bce32e51`
and `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`.
The run also warned that `uartboot.mem` was absent; the patched
`SIMULATION` fetch path took its data from the external instruction input.
There was no first mismatch or retry.

This proves one native instruction request, matching response pulse and
address progression for the exact patched Aquila source. It does not prove
a data request, AXI bridge, architectural instruction retirement, physical
RAM count or P2-A closure. Raw command, output and GNU Time files remain at
the private root above. The final fixture passed syntax and diff checks.

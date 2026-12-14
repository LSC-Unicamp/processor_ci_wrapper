# Aquila native load request and response

Foundation: Wrapper `c994558`. The new
[focused testbench](../tests/fixtures/p2a_aquila_native_load_tb.sv)
(SHA-256 `e62bc39fc4effb16e1fead62c1e88e5679c538a089f2602b677237cd7b7ce715`)
reused the exact private patched 27-source setup from the
[accepted Aquila JSON receipt](p2a-aquila-json-observation-2026-12-14.json)
(SHA-256 `65bd621e09d2e03f591ebb6ee3d8e6e57aa14980ea5bc1ca35f8d3f8662a0c90`).
All 27 copied source hashes and `/usr/bin/verilator` SHA-256
`d74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9`
matched before the build; the copied source hashes matched again afterward.
The test drives `lw x1, 0(x0)` (`0x00002083`) in the low word of a 256-bit
instruction line at address zero and NOPs for subsequent fetches. Separate
instruction and data responders each assert one-clock `done` only after
sampling their own source-attributed strobe. The data responder supplies
`0x11223344` in each word of its 256-bit input.

Resource preflight: 14,819,147,776 bytes MemAvailable and 7,951,785,984
bytes free in `/tmp`, above the 12 GiB/4 GiB gates. The separate build root
was `/tmp/p2a-aquila-native-load-63vi2u86`. The sole compile used
`/usr/bin/verilator --binary --timing -j 1 --Mdir
/tmp/p2a-aquila-native-load-63vi2u86/obj_dir --top-module
p2a_aquila_native_load_tb -DSIMULATION -Wno-fatal`, followed by the two
private include roots, 27 copied source paths in the accepted receipt's
exact order, and the testbench. It exited 0 in 5.631 s at 399,292 KiB peak
process RSS. The sole run used the resulting `Vp2a_aquila_native_load_tb`,
exited 0 in 0.008 s at 4,376 KiB peak RSS, and stopped at 1.195 us. The
private root contained 33 files totaling 1,725,681 bytes afterward. Both
subprocesses had 90-second caps; neither reached one.

The raw run reported:

```text
AQUILA_LOAD_IMEM_REQUEST cycle=6 address=00000000
AQUILA_LOAD_IMEM_RESPONSE cycle=7 address=00000000
AQUILA_LOAD_IMEM_REQUEST cycle=8 address=00000004
AQUILA_LOAD_IMEM_RESPONSE cycle=9 address=00000004
AQUILA_LOAD_IMEM_REQUEST cycle=10 address=00000008
AQUILA_LOAD_IMEM_RESPONSE cycle=11 address=00000008
AQUILA_LOAD_DMEM_REQUEST cycle=12 address=00000000 rw=0 sel=f
AQUILA_LOAD_DMEM_RESPONSE cycle=13 address=00000000 data=11223344
AQUILA_LOAD_RESULT imem_req=58 imem_rsp=57 dmem_req=1 dmem_rsp=1 dmem_addr=00000000 dmem_rw=0 max_imem_addr=000000e4
```

The final instruction count includes one pending response at the bounded
stop. The first data request is a read at address zero, with all four byte
lanes selected. Fetch requests continued after its response, reaching
address `0xe4`. The testbench checks the first instruction and data
request/response counts and the expected data address/direction. There was
no first mismatch or retry. The run warned that `uartboot.mem` was absent;
the patched `SIMULATION` fetch path used the independent instruction input.

Compile stdout/stderr SHA-256 values are
`ec63399a979d888a2949c9c31dbaeaea28810f73704f632b08dfbe4e87bddb78`
and `f45a0eb33210db69c296677fc9ee2d8505e1cc81774e6627eb719c371ba6e24b`;
run stdout/stderr SHA-256 values are
`807bf3ba9948aeebd737c5094fb066f52e035910a47f02100325f5abb480ed7f`
and `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`.
Raw command, output and GNU Time files remain in the private root above.

This proves one native instruction-origin fetch and one native data-origin
load request with independent response pulses for the exact patched source.
It does not prove architectural load retirement or data use, device/cache
behavior, an AXI bridge, physical RAM count, named AXI Dual role admission,
or P2-A closure. The fixture compiled and the staged diff check passed.

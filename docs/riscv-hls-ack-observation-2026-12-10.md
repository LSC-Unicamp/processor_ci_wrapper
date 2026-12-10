# riscv-hls ACK and bus observation analysis

This is read-only Wrapper analysis of Inspector HDL 3A's pinned real-core
preflight. It does not qualify the core, change RV-Bench, or close HDL 3A.

## Pins and evidence

- RV-Bench HEAD: `bc479527debe00bee704f16a86b2ae739114adad`.
- Prepared riscv-hls source HEAD: `c2d40eb8ff6899b70f81cbb67690039c932a2c42`.
- Flat config SHA-256: `373081a3dd2516fed8652928b4814d3200cae9d5cc54a1de73c0e75e4c37f962`.
- Overlay `overlay/riscv-hls/wrappers/riscv-hls.vhd` SHA-256: `932e0028cac2dd4a5af1c71adb88428198a95737623febca6bd5a6cd2fd96f26`.
- The neutral `core-config/v1` 1.1.0 projection retains three ordered `work`
  VHDL sources (`cpu_step_csr.vhd`, `cpu_step.vhd`, `write_reg.vhd`), top
  `cpu_step`, and GHDL flags `--std=08 -fsynopsys -frelaxed`. Inspector's
  `docs/hdl_discovery_checkpoint.md` (HDL 3A riscv-hls preflight) describes
  its two earlier GHDL/Cocotb attempts.

The HLS `cpu_step` entity has four byte-lane `mem*_ce0/we0/address0/d0/q0`
interfaces and no ACK, stall, or clock-enable input. Its FSM produces the
memory enables independently of the overlay's bus response. In the overlay,
`core_cyc` is the OR of the four memory chip enables, `core_stb` follows
`core_cyc` (lines 183–197), and `mem_q_s` captures `core_data_in_mux` on an
enabled read edge (lines 150–180). Both `PIPELINED_WISHBONE` branches assign
`core_ack` into `core_ack_mux` (lines 124–142), but `core_ack_mux` has no
consumer. The default `PIPELINED_WISHBONE=false` does not change this.

One additional bounded probe used the same pinned projection, `/usr/bin/ghdl`
6.0.0 and Cocotb 2.1.0 in disposable `/tmp/inspector-hdl3a-realcore-6udhdjv3/`.
It held `core_ack=0`, saw the first read request with
`cyc=stb=1`, `we=0`, `sel=15`, `addr=0`, supplied NOP data `0x00000013`, and
sampled the next rising edge with ACK **still zero**. At 50 ns it observed
`cyc=0`, `stb=0`, `ack=0`; GHDL/Cocotb exited 0 with one passing test. The
post-request address was `0000000000000000XXXXXXXXXXXXXX00`, so the probe
logged its bits without converting that inactive address to an integer.
The scratch log and XML are at that path; no repository input was written.

## Classification and next boundary

The earlier post-ACK `cyc=1` assertion was a probe error. The second probe's
integer conversion of an inactive address was also a probe error. The new
ACK-low observation and the static netlist path independently establish a
separate overlay limitation: the exposed `core_cyc/stb` request can end
without `core_ack`, so it cannot be treated as a classic Wishbone transaction
that waits for acknowledgment. The probe does not establish instruction
execution, a completed bus transaction, or the behavior of a later fetch.

The smallest sound diagnostic correction is to observe this overlay as a
custom synchronous HLS memory interface: sample address only while its CE
derived request is active, provide read data at the required synchronous
edge, and report ACK-independent request termination explicitly. A negative
ACK-low check should block any claim of Wishbone response-aware completion.
Merely gating `mem_q_s` with ACK would not demonstrate a working adapter: the
HLS FSM has no exposed stall input and may sample `mem*_q0` on its own schedule.
True variable-latency Wishbone support therefore needs a separately designed
and tested bridge or a core control change. No overlay code change is made
pending the cross-tool protocol decision.

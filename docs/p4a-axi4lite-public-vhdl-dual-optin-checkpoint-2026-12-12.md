# Public VHDL AXI4-Lite dual true selection checkpoint

The public generated VHDL route previously rejected authored
`interface.decoupled_write_opt_in=true` with `AXI-Lite`/`Dual`. The adapter
source already contains the reviewed default-off write state machine, but
the generated dual VHDL text left both adapter declarations in the concurrent
region and left `DATA_ACLK`/`DATA_ARESETN` undriven. The selected route now
places both adapter declarations in the declarative region, drives the data
adapter clock/reset from `clk_core`/`not rst_core`, and forwards
`DECOUPLED_WRITE_OPT_IN => true` to both 32-bit adapters. Omitted and explicit
false dual output remain byte identical.

The true dual profile requires each of the 16 feedback inputs and each of
the 22 forward channel outputs to have its exact role name, one-to-one
mapping, direction and resolved `std_logic` or `std_logic_vector` width.
`DATA_ACLK` and `DATA_ARESETN` are adapter-owned, and the Processor must
have the selected `clk_i`/`rst_ni` inputs. Missing, literal, aliased,
cross-role, wrong-mode and wrong-width candidates fail before promotion.
One focused pure suite passed 46 cases with two HDL cases deselected.

One resource-gated generated-wrapper GHDL analysis, elaboration and short
run passed. The fixture used independent delayed Wishbone sinks: the core
side completed a write then read at addresses `0x1040` and `0x2080`, while
the data side completed an independent read at `0x3000` returning
`0xCAFEBABE`. The Processor reported core AW/W/B/AR/R handshakes
`1/1/1/1/1` at 235 ns and data AR/R handshakes `1/1` at 105 ns. The sink
reported exactly two core requests and ACKs and one data request and ACK
at 280 ns. No first mismatch occurred.

The exact generated wrapper SHA-256 was
`fab7e42281ae78d639aa7f4c6b7aabdf1078d10013b075894b7572a858bdb381`
(9,989 bytes); fixture core and bench SHA-256 values were
`450be8bcd622aff4d4173bb2ec52e33f82931c93b4fdbf78a7fbaf04bebc3cf1`
and `529d648d4bf7a4365612c815848a9bc498c91a23df5323e84022a577637f240d`.
The selected adapter SHA-256 was
`5bc44e0de92a13abe76556ef1df5cb3be43ea0835abec34ffb092f7a025c440b`.
The GHDL argv, output, return codes, per-step RSS and scratch sizes are in
`/tmp/p4a-vhdl-dual-active-run/pytest/test_dual_active_generated_wra0/checkpoint.json`.
The largest GHDL step RSS was 12,432 KiB, final fixture scratch was 25,800
bytes, and the focused pytest process took 0.28 s with peak RSS 47,520 KiB.
Launch preflight found 23,714,108 KiB MemAvailable and 15,832,973,312 bytes
free under `/tmp`.

After this HDL run, a source-only guard was tightened to reject reserved
adapter clock/reset ports and wrong forward-channel roles. Pure re-rendering
from the final source produced the *same* 9,989 wrapper bytes and SHA-256.
No second HDL run was made. This qualifies one selected generated dual
fixture, not general AXI4-Lite behavior, every topology, or a production
default. P2-B and P4-A remain Open.

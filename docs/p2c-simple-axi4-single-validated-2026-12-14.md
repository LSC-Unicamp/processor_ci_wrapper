# Pinned simple AXI4 Single staged validator

Foundation: Wrapper `7f219aa`. This high-risk increment adds a model-free
validator for the exact selected 32-bit simple AXI4 Single SV and VHDL
generated fixture. The public `build_wrapper` flag and candidate promotion
hook are coordinator-owned and are **not** in this commit. P2-C and parent
Phase 2 remain open until that public hook, two current-tip public jobs per
declared profile and known-good-preserving rejection are reviewed.

`validate_staged_simple_axi4_single(candidate, validation_root, *, is_vhdl,
source_files)` requires exactly one regular selected source and exact SHA-256
pins for source, candidate, production-owned bench, adapter and HDL tool.
The SV candidate hash is
`c642710b30227bfeb691f542cd7cc04e8b7aa10d8434015f9c8d6e78e14377ee`;
the VHDL candidate hash is
`21f09a84a2e07b0390486bcfd4b13b4e258f9f9f9457bba59e1a0abeddddee83`.
Changed bytes reject before build. It checks at least 12 GiB MemAvailable and
4 GiB free in `/tmp`, uses separate build roots, `-j 1` for Verilator,
bounded subprocess timeouts, and verifies pins again after the run.

The SV bench is the accepted independent delayed-Wishbone-sink write/read
fixture copied into `core/fixtures/p2c_simple_axi4_single_tb.sv`. It checks
AW/W/AR/B/R handshakes, two held requests and delayed ACKs, write/read
payload and response hold. The VHDL bench is the corresponding accepted
source-owned fixture in `core/fixtures/p2c_simple_axi4_single_tb.vhd`;
its final report requires exactly two checked requests and ACKs. A zero-exit
compile and run plus one matching pass record are mandatory. The module
records exact argv, return codes, wall time, peak process RSS and retained
stdout/stderr under the private validation root.

The focused test used only directly implicated generated fixture helpers and
this new validator. Its first invocation passed both SV jobs and both pure
candidate-drift controls. The first VHDL compile/elaboration/run also passed
its HDL oracle at 280 ns but the validator rejected the pass record because
GHDL prefixes report lines with source and time. The parser was corrected to
recognize that exact record inside the prefixed line, and the VHDL-only
two-job retry passed. No HDL source or oracle was changed for the retry.

| Language | Accepted repeated result | Measured peak RSS and scratch |
| --- | --- | --- |
| SV | Two separate Verilator builds/runs; one `PUBLIC_SIMPLE_AXI_ACCEPTED_PASS` per job | Build 397,916/399,832 KiB; scratch 893,753/893,752 bytes |
| VHDL | Two separate GHDL analysis/elaboration/runs; one `PUBLIC_VHDL_SIMPLE_AXI_ACCEPTED_PASS requests=2 acks=2` per job | Run 12,220/11,920 KiB; scratch 2,153 bytes each |

The exact `stage_*.argv`, `stage_*.stdout`, `stage_*.stderr` and `time_*.txt`
files are retained under
`/tmp/p2c-simple-axi4-single-validated-20261214` and
`/tmp/p2c-simple-axi4-single-vhdl-retry-20261214`. The two corresponding
generated candidate byte strings match within each language. Python syntax,
diff check and two pure candidate mutation controls passed. This check is
limited to the named `simple32-id4-onebeat-okay-v1` one-beat subset and the
exact fixed test sources. It does not establish full AXI4 bursts, other IDs,
error responses, arbitrary RTL or public promotion until the coordinator
wires and checks the staged selection.

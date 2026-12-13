# P0-A executable profile matrix — source audit

`python scripts/p0a_executable_profile_matrix.py --output docs/p0a-executable-profile-matrix-2026-12-13.json` regenerates the [machine-readable matrix](p0a-executable-profile-matrix-2026-12-13.json) from retained receipts. It verifies the CV32E40S referenced artifact hashes and the selected case results. The matrix links exact argv locations inside the saved JSON and pins each receipt by SHA-256 and its committing revision. This audit invokes no HDL tool.

| Profile | Accepted evidence | Corpus status |
| --- | --- | --- |
| Classic non-pipelined Wishbone | One executed synthetic SV directed fixture; exact Verilator command, generated artifact hashes, source and tool hashes; independent monitor and oracle pass with 4 responses, 4 accepted events and 1 completion | Covered as synthetic; no real-core classic timing claim |
| Pipelined Wishbone | Real Ibex selected overlay executes a signature smoke | Supplement only; it does not satisfy classic timing |
| AHB | Real selected NOEL-V VHDL overlay executes 15 GHDL commands and ends in a runtime timeout. The new replay retains the first 0 ms endianness warning, the 40,005 ns timeout, source/tool/config/wrapper hashes and commands. It records no AHB bus transaction. | Known failing integration, with bus cause unresolved; a selected synthetic independent-sink case is still needed for supported AHB protocol coverage |
| Simple AXI4 | Selected generated synthetic SV Single and VHDL Dual receipts with exact config, source, core, wrapper, bench and command pins | Covered only for the `simple32-id4-onebeat-okay-v1` subset |
| AXI4-Lite | Selected generated synthetic SV Dual receipt with exact config, core, wrapper, bench and command pins | Covered only for the selected bounded opt-in case |
| Real failure classification | Matched CV32E40S A/B/C controls and seven hash-checked raw artifacts | A and B have first absent reference retirements and bounded noncompletion; neither is a completed wrong final state |

The synthetic profiles establish explicit Single and Dual sink arrangements, and both HDL languages are represented. The two real signature-smoke cases do not independently prove their actual memory-role topology. Older synthetic receipts pin their tool invocation and source bytes but generally omit a historical binary digest; the matrix does not substitute a current binary hash for that missing historical field.

The smallest remaining executable profile is a selected VHDL AHB NONSEQ SINGLE read with `HOLD_SINGLE_REQUEST=true` and an independent delayed-ACK Wishbone sink. `scripts/p0a_ahb_synthetic_receipt.py --preflight` checks the accepted adapter source pin, bench/config hashes and installed GHDL without simulation. Its executable mode would perform one GHDL analysis, elaboration and bounded run, retaining exact argv, output and artifact hashes. It is intentionally unrun while another Wrapper lane owns the simulator slot. The frozen P0-A representative criterion is **not yet met** by this matrix.

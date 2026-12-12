# Wrapper frozen gate closure audit and NEORV32 reset check

Foundation: `6d519b6`. The denominator remains the 13 IDs in
`active-phase0-1-2-4-freeze-ledger.md`; this review changes no criterion or
status. The ledger's row prose records earlier checkpoints, and its dated
addenda include the accepted T02x, NEORV32, selected AXI4-Lite, bundled-sink,
casefold and source-isolation work through this foundation. A passed fixture is
evidence for its stated profile, not for every variant in a gate.

| Gate | Closure blocker under its existing criterion |
| --- | --- |
| P0-A | The two historic signature-pass/RV32I-fail CV32E40S cases still end as bounded noncompletions; completed wrong final states and representative pinned breadth are absent. |
| P0-B | Shared schema and port/controller semantic approval, including old-config acceptance, remains open despite wrapper-local codecs and neutral projections. |
| P0-C | Public model-free generation and canonical-input/known-good reproducibility are not established for all accepted paths; current F03x and VexRiscv receipts are narrower. |
| P1-A | Named real-core protocol classification and the full accepted/completed, reset, direction and field matrix are not complete; F03x custom and selected AHB evidence is bounded. |
| P1-B | Real role/backing topology and the declared seeded delay, cancellation, width, subword and address matrix remain incomplete; one NEORV32 split-image case does not cover them. |
| P1-C | T01–T09 directed workloads and two completed wrong-final-state RV32I counterexamples remain absent; signature smoke cannot fill this gap. |
| P1-D | Strict/per-case status has selected sentinel and synthetic VHDL evidence, but real-core response parity, ISA-level status and shared report approval remain open. |
| P2-A | Typed observations exist for selected SV and VHDL tops; generic/role/topology selection and unsupported variants are not generally resolved. |
| P2-B | Selected F03x, T02x and NEORV32 bindings and selected AXI4-Lite paths coexist with unqualified general typed operations, defaults, null semantics and adapter variants. T02x's selected bundled sink and held bridge do not validate an arbitrary external responder. |
| P2-C | Private copies and opt-in hashes cover selected in-tree inputs; consumed include completeness, missing/generated paths, remaining races and broad known-good reproduction are open. |
| P4-A | Independent selected AXI4-Lite/AHB probes pass, but declared widths, topology, stalls, resets, errors and channel fairness are not a complete supported-variant matrix. Simple AXI4 has measured handshake violations. |
| P4-B | One selected NEORV32 split-image and synthetic width/mask checks pass; physical backing, conversions and broader machine parameters remain unqualified. |
| P4-C | Selected T02x bundled-sink effective-job receipt and bounded F03x job comparison exist. Historical final-job equivalence and classified source/argv/generic drift for all required prepared jobs, particularly executable NEORV32 equality, remain unavailable. |

None of P2-B, P4-A or P4-C can honestly close on the current accepted evidence.
P4-C has the clearest next finite **profile** decision: compare one pinned
NEORV32 prepared final job against its frozen job, classifying every selected
source/library/generic/argv difference. That would advance P4-C, but it would
not by itself meet the full gate. P2-B needs a declared supported-profile
matrix before a fixture count can be used as general mapping coverage; P4-A
likewise needs explicit variants and an independent acceptance matrix.

## Finite NEORV32 bridge check

`tests/test_p2a_neorv32_bridge_reset_recovery.py` renders the actual selected
`render_record_bridge()` text with pinned `neorv32_package.vhd` in a private
GHDL bench. Its independent ACK drivers hold both instruction read and data
write requests ACK-free, reset both pending roles, pulse both canceled old ACKs
after reset release while no new request is pending, then issue distinct new
requests at `0x80` and `0xA4`. Two further ACK-free cycles retain the new
fields; staggered fresh ACKs deliver exactly one response per role with new
data, followed by an ACK-free edge without duplicate response. The test does
not borrow the bundled combinational memory model.

The sole resource-gated GHDL setup/run passed on the first attempt at 106 ns:
`NEORV32_RESET_RECOVERY_PASS canceled=2 idle_old_ack=2 fresh=2`. Before launch,
MemAvailable was above 12 GiB and `/tmp` free above 4 GiB. All four analysis,
elaboration and run calls returned zero; the largest recorded process RSS was
13,664 KiB and final scratch was 11,368 file bytes. Exact argv, stdout,
stderr, timing, source and bench SHA-256 pins are retained in
`p2a-neorv32-bridge-reset-recovery-2026-12-12.json` and the raw private root
`/tmp/wrapper-neorv32-bridge-reset-run`.

This proves idle old ACKs are ignored and the two reset-cleared roles recover
under the measured sink schedule. An untagged old ACK arriving *after* a new
request becomes pending is indistinguishable from that request's fresh ACK;
the downstream responder must suppress that timing or carry transaction
identity. The generated Wrapper and general external responders are not
qualified by this bench. NEORV32 ISA behavior, P2-A/P2-B/P4-B/P4-C and the
13 gate statuses remain open.

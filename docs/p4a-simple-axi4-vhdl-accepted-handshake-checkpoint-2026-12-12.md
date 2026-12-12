# Simple VHDL AXI4 accepted-handshake option

Foundation `159e90b2f22ec4acdb7c11e83d29ab9df5786859`; original adapter
SHA-256 `37c717153d5e495ee708a3c8a570c5400ee34a9c19b9c786fdfe6047a313d28e`.
The default-off `ACCEPTED_HANDSHAKE_OPT_IN` generic keeps the existing
adapter processes and the separate default-off read-data hold option. The
selected branch stores AW address/ID and W data/strobe independently and
starts the Wishbone write only after both sampled READY/VALID handshakes.
It starts a read only after sampled AR acceptance, holds registered WB fields
until ACK, and holds B/R response VALID until sampled READY.

One independent-sink GHDL bench compared the two branches. The legacy first
WB write occurred with zero sampled AW/W handshakes. The selected branch
accepted AW alone without a WB request, then accepted W and issued one write;
its later AR acceptance issued one read. Both requests remained stable for
two sink samples before independent ACKs. B and R were held under READY-low
and each retired once. Final selected counts were AW=1, W=1, AR=1, WB=2,
ACK=2, B=1, R=1. One analysis, one elaboration and one 120 ns run passed on
the first attempt. Peak process RSS for the run was 11,988 KiB and total
scratch size 8,696 bytes. The adjacent receipt pins exact source, argv,
timing, stdout and resource measurements.

This is an adapter-local selected profile. Burst/LAST, error response,
other widths, reset phases, fairness, public generator selection and full
AXI4 support remain unqualified. Existing simple VHDL source-pinned tests
need only exact SHA requalification after integration; their historical
negative assertions remain represented by the legacy instance here. P4-A
remains Open.

# Source-decoded CV trap-context stores in saved T05 runs

The earlier independent Sail plan matches every accepted `I-sb-00` and
`I-sh-00` DATA store outside the platform handler. Sail takes 30 handler
iterations, whereas each selected CV32E40S receipt takes one, and the
saved context values differ. This checkpoint supplies a separate bounded
oracle for the eight CV handler bus writes without borrowing any bus store
payload as its own expectation. No HDL or new reference simulation ran.

The pure oracle reads the same SHA-pinned final ACT ELF and saved CV report
as the accepted Sail plan. It decodes each handler `sw` instruction at its
source PC, checks that RVFI retired those exact instruction bits in order,
and replays all **prior** RVFI destination-register updates from reset.
For each store, `rs1 + signed S-immediate` predicts the bus address and the
prior `rs2` value predicts the full 32-bit bus data. Missing prior register
values fail closed. The separate retired-memory write record must also
agree with both predictions. This uses source instructions and the
retirement stream as independent inputs to the bus-data check; it does not
use a DUT bus write to predict itself.

Both saved cases pass all eight predicted address, mask and data values.
The first seven target the handler context words at `0x8380`, `0x837c`,
`0x8384`, `0x8378`, `0x8374`, `0x8370` and `0x836c`; the final store writes
one to `0x8108`. With the accepted Sail body plan, the comparator now covers
all 170 and 166 accepted DATA stores in their saved order. Focused controls
reject a changed bus address/mask/data, changed retired-memory value,
changed prior RVFI register value, missing prior register update, changed
source instruction and duplicate retirement order. Four pure tests pass;
syntax and staged diff checks are clean.

This is an exact **bus-versus-retired-state** oracle for the selected one
handler iteration. The prior register values are observations from the same
CV32E40S run, so a core that retires a self-consistent but architecturally
wrong register value could still pass this handler check. Sail's differing
interrupt schedule does not furnish an independent expected trap-context
GPR sequence. The independent Sail plan covers all 320 non-handler stores
across the pair; the handler oracle closes their bus-payload gap under its
stated retirement-state assumption. The historical `I-sb-00`
`captured_nonpass` receipt remains unchanged, and P1-C remains Open for the
reusable public per-case gate and other frozen workloads/profiles.

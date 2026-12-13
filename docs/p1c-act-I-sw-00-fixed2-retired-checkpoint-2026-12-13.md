# I-sw fixed2 retirement checkpoint

The adjacent `p1c-act-I-sw-00-fixed2-parity-rearm-drain-logger-2026-12-13.json.gz`
and `.json.stdout.gz` preserve the one corrected private ACT run. This run
uses the pinned printer map, private CV32E40S OBI parity correction, fixed2
per-port ACK scheduler, identical-request rearm and post-RVFI logger edge.
Observed-top SHA is `36c114a784dd4a136295b0563128dd9beb9c25a9b9732b02768f4eb2520d172e`,
C++ SHA is `f4c34c187027924416f91a0995473d2733e336a1996fd299a7782d2418f76d5b`,
and private wrapper SHA is `a956e7efae78fbc3b01716d5e10f610453136d50b512b73fa6c2f06ff3d17a20`.

The compile and run returned zero in 16.149 and 0.066 seconds. Peak child
RSS was 347108 KiB; scratch was 183312838 bytes. The source preflight and
12 GiB/4 GiB resource gate passed. The validator found the expected tohost
value. The accepted terminal DATA write at tick 8006 and RVFI store at order
1824 both have address 0x0001a3a0, mask F and data 1. The logger-edge drain
marker occurs once at half-cycle 16017, without timeout. All 163 accepted
DATA writes reconcile with 163 RVFI stores; 1999 CORE and 530 DATA read
responses match the replay, the fixed2 scheduler has no first mismatch,
52 printer bytes match the ACT pass message, and final RAM replay has no
first mismatch. All 15220 Sail signature words compare equal.

The final image already contains those Sail signature words. Their equality
alone is not execution evidence; the accepted writes, RVFI stores, read
responses, printer output and terminal store provide independent checks.
This is one private I-sw-00 fixed2 workload checkpoint for T07. It does not
qualify fixed1/fixed5, seeded T08, other packages or the public selected
wrapper, so the runner retains `qualified=false` and P1-C remains Open.

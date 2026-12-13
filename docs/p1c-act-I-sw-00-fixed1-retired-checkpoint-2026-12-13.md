# I-sw fixed1 ACT checkpoint

The adjacent immutable `json.gz`/`json.stdout.gz` receipt records one private
I-sw-00 run with fixed1 per-port waits, corrected private OBI parity, identical
request rearm and ACK-to-RVFI logger drain. Compile/run returned zero in
15.994/0.054 seconds; peak RSS was 346688 KiB and scratch 183313090 bytes.
The validator passed. The terminal store retired at RVFI order 1824 and the
drain marker fired once at half-cycle 12619 without timeout. All 163 accepted
DATA writes match 163 RVFI stores. The scheduler has no first mismatch; 2100
CORE and 530 DATA responses, 52 printer bytes, the final RAM replay and all
15220 Sail signature words match their respective oracles.

This selected private fixed1 I-sw receipt advances T07 only. Signature words
were preloaded, so their equality alone cannot prove execution. Other
workloads and the public wrapper remain unqualified; P1-C stays Open.

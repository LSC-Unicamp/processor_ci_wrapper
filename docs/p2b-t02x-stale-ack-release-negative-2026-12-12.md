# Selected T02x reset-release stale ACK negative

The prior source review identified an untested reset-release ACK boundary.
This separate bounded fixture pins the exact selected RV-Bench
`config/cores/T02x.json` SHA-256 `e553717e240871382696d97e238b4c92c549c46e6f04761e55da8a93cd8de843`
and the emitted bridge source SHA-256
`e35fb86cb9a09aaa21dbf3ef5702e907f3c7d5b29f0873bb3ca78a25698091e6`.
The public true-only preflight passed. The fixture compiles the production
bridge declarations and statements in a synthetic core with independent
instruction and data sinks; it does not execute the real CPU.

The first requests at instruction address `0x10` and data address `0x3c`
were cancelled by reset. Their sink kept the old ACKs and old data asserted
across reset release. New requests at `0x14` and `0x40` were held. The sink
issued no new ACK for either address. At 56 ns, both bridges nevertheless
withdrew their new requests and presented response-valid with the old words
`0xa5a5a5a5` and `0x5a5a5a5a`. The negative oracle passed, which means this
specific stale-response defect was reproduced. It is outside the accepted
held-request fixture, whose sink deasserts ACK outside an active request.

One GHDL analysis, elaboration, and run in a private root returned zero with
fixture SHA-256 `8a61aa97c692df96c9c6850b88752a0b18c2be78013e438d46b687a084124263`.
Launch preflight saw 24,146,477,056 bytes MemAvailable and 15,794,024,448
bytes free in `/tmp`. The three peak process RSS values were 7,388, 7,872,
and 9,176 KiB; final scratch use was 7,476 bytes. Exact argv and raw output
are retained at
`/tmp/wrapper-t02x-stale-ack-run/test_stale_ack_release_negativ0/checkpoint.json`.

A finite correction candidate is to require ACK low in each idle grant and
capture predicate. That would quarantine an ACK that remains high after
reset until it drops. It does not identify an old ACK pulse that arrives
after a fresh request starts; that case needs a stronger sink contract or a
transaction identity mechanism. The correction requires separate accepted
immediate/delayed public-run requalification before integration. Production
and the frozen ledger are unchanged here; P2-B remains Open.

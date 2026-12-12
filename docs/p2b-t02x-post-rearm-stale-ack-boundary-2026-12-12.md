# T02x ACK provenance after rearm

The selected T02x bridge at Wrapper foundation `16262a5` has no response ID. Its
instruction and data state machines require ACK low before an idle request is
granted, then accept the next high ACK while a request is outstanding. The exact
selected RV-Bench config SHA-256 is
`e553717e240871382696d97e238b4c92c549c46e6f04761e55da8a93cd8de843`;
the production bridge source SHA-256 is
`f084c12f78524caede3c09b8f2363146ede0dae674cb3770b7e585b83b4ae560`.

One test-only GHDL fixture rendered that exact production bridge text, with an
independent sink that accepted only the old instruction/data requests at
`0x10`/`0x3c`. Reset canceled them. Both ACK lines were low when distinct new
requests at `0x14`/`0x40` were granted at 45 ns. The sink then returned its
**old** ACK and words at 50 ns, while supplying no new completion. At 55 ns the
bridge captured those words; at 56 ns its core response-valid signals carried
`0xA5A5A5A5` and `0x5A5A5A5A` as though they belonged to the new requests.
This is the first attributable mismatch. The saved
[VCD](../tests/fixtures/t02x_post_rearm_stale_ack.vcd) is 3,480 bytes, SHA-256
`5d54095e7d871f185885e8c38dfebc6d62d1f6dbecdac861ac3a7db981c5b2bf`.
The [receipt](p2b-t02x-post-rearm-stale-ack-2026-12-12.json), SHA-256
`bd5622338bee7c2f6e0bd724e16a312864eba9b28a2d45af181558fb599a25f3`,
retains exact analysis/elaboration/run argv and outputs; all three GHDL calls
returned zero, with peak process RSS 7,440/7,928/9,648 KiB. A first attempted
oracle incorrectly sampled the one-cycle grant *after* its acceptance edge and
failed at 46 ns; its corrected targeted rerun produced the stated witness. No
production code changed.

The supported selected sink contract is therefore precise: after reset
cancels a request, the sink must never assert a completion for that canceled
request after ACK has gone low and the Wrapper has accepted a new request.
It must qualify every ACK/data with the currently outstanding CYC/STB request.
An old ACK that overlaps a new outstanding request is electrically identical
to a genuine new ACK on these untagged lines, so an ACK-low interval or a
finite timer cannot identify it in general. The existing public config has no
authored sink reset declaration that could be validated, so this checkpoint
does not add a nominal preflight policy or call the physical case fixed. A
future public qualification boundary would need a reviewed explicit sink
contract plus a sink-facing check, or a tagged/epoch response interface for
general stale-response tolerance.

The earlier ACK-held-across-release case is still blocked by the accepted
ACK-low rearm guard. This new post-rearm negative is a distinct unsupported
case. P2-B and the frozen 13-gate ledger remain Open/unchanged.

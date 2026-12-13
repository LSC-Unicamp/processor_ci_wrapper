# Private ACT repeated identical OBI request correction

The corrected-parity fixed2 I-sw run matched the zero-delay RVFI stream
through order 1,333, then stalled after one CORE grant for address
`0x00001E58`. Its accepted request remained asserted with identical fields,
but the private delayed scheduler treated those unchanged fields as the
already served transaction forever. The original zero-delay reference
fetches that address twice around a control-flow redirect. This is a private
test-responder defect, not proof of a production wrapper failure.

The scheduler now rearms on the next sampled asserted OBI request after
every accepted grant, even when fields equal the prior transaction. Each
new capture still waits its selected delay and yields one grant; changing
fields before that grant still fails. Withdrawal before grant cancels it.
The pure control covers two consecutive identical-address handshakes,
changed-address rearm, cancellation, and rejection of an early duplicate
grant. It also confirms the zero-delay ACT top remains byte-identical.
The newly prepared I-sw/fixed2 private top SHA-256 is
`cd0a3fc8644bdeda1ffd0f044bbe381b97cc8bd0119767cb314237841291bde0`;
the historical fixed2 top SHA-256
`b41ecfbf7198bef770945b9eb5e24958740646a5fb1b56f8e5e96a0b8554c751`
and its failed receipt remain unchanged. The private parity-corrected
wrapper stays pinned at
`a956e7efae78fbc3b01716d5e10f610453136d50b512b73fa6c2f06ff3d17a20`.

No new HDL run was made for this source checkpoint. The next bounded run
must check the new sampled grant sequence, full read and write responses,
RVFI stores, ACT completion and final memory state. T07/T08/P1-C remain Open,
with the frozen checklist and criteria unchanged.

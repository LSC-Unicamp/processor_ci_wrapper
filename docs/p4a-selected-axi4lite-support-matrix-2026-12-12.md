# Selected AXI4-Lite evidence matrix

Foundation `b359318`. This is an evidence inventory under the existing
P4-A criterion in `active-phase0-1-2-4-freeze-ledger.md`. “Measured” below
means the exact selected fixture, not general AXI4-Lite support. The frozen
gate remains Open; the 13-ID denominator and ledger are unchanged.

| Public generated route, true-only `decoupled_write_opt_in` | Selected behavior measured with an independent Wishbone sink | Still needed before a declared support claim |
| --- | --- | --- |
| SV core, 32-bit Single | Corrected eight feedback inputs; AW-before-W delayed write, held B; write then read and read-first with two delayed ACKs, held B/R, exact request/handshake counts (`2d02521`, `65f491c`, `bc59c67`). A core write uses WSTRB `E` in the pinned generated source. | Public error paths, reset at each pending/held channel phase, other masks and alignments, repeated arrivals and fairness; current source pins and executable job receipts for a complete declared profile. |
| SV dual, 32-bit Dual | Two true-only adapters and per-role feedback; same-address independent roles, crossed write/read roles, both error directions, reset with staggered late ACKs, one-hot low/high byte writes, current-pin write/read control (`75ff39d`, `17f606b`, `8dba6f9`, `d76a8b8`, `5ced8bb`, `414c093`, `278fb6a`). | Complete role/channel ordering and fairness matrix, reset timing outside measured cases, all supported masks/alignments and response identity after a new post-reset launch. `2bfe127` proves that a same-role old untagged ACK at that point is indistinguishable without a sink cancellation contract or tag. |
| VHDL core, 32-bit Single | Public true-only feedback with case-insensitive port and direction matching; AW-before-W core write, subsequent read, delayed ACKs, held B/R; WSTRB `E` checked at the independent sink (`2a640f7`, `51b76ac`, `13962a2`). | Public error/reset, mask/alignments beyond this one write, repeated arrivals and fairness, and a current complete declared-profile receipt. Direct adapter-only 64-bit and error/reset checks do not automatically qualify this generated route. |
| VHDL dual, 32-bit Dual | Two true-only adapters and independent roles; core write/read plus DATA read, both role errors, reset/late-ACK, lowercased DATA feedback binding (`4700a9f`, `0896781`, `74efb15`, `e254461`). The new check below adds DATA one-hot low/high byte writes. | Crossed operations and same-address interference, full fairness/channel ordering, wider masks/alignments and reset schedules. |

Direct adapter probes separately measure 64-bit `SEL=A5`, both write arrival
orders, error responses, held response reset, repeated write/read arrivals,
partial AW versus AR arbitration, write/read-first and mixed write-read-write
serialization in SV and VHDL. Those probes pin adapter behavior but do not
select every generated-wrapper topology or demonstrate all widths and
independent concurrent completions. The simple AXI4 adapters lack burst/LAST
ports and launch a Wishbone request before the sampled AXI handshake in
bounded negative fixtures; they have no full AXI4 support claim.

## Minimum remaining acceptance decision

The first requirement is an explicit supported-variant declaration: bus
flavor, 32/64-bit widths, Single/Dual roles, mask and address alignment,
error signal presence, sink reset/cancellation contract, and which channel
orders/arrival overlaps are accepted. Then independent tests must cover each
declared combination's accepted/completed counts, captured fields, held
responses, stalls, reset and errors through the public generated route. The
last step is fail-closed handling for every unselected combination. Until
that matrix is approved, adding isolated passing fixtures cannot establish
the gate's “each declared supported adapter” condition.

## Bounded VHDL DATA byte-lane check

`tests/test_p4a_axi4lite_public_vhdl_dual_byte_lanes.py` uses the current
public generated VHDL dual true route and checks two independent DATA writes:
`0x3000`/`SEL=1`/`0x000000A5`, then `0x3004`/`SEL=8`/`0x5A000000`.
The DATA sink delays each ACK for three stable request samples and rejects
wrong address, data, mask, duplicate or changed fields. The other core role
performs its existing checked write/read with its own sink. AXI AW/W/B counts
and held B responses are checked in the processor fixture. This is one
32-bit two-write profile; it does not decide general lane/endianness or
full protocol support.

The sole resource-gated GHDL analysis/elaboration/run passed on its first
attempt. Both DATA writes produced distinct checked delayed requests and ACKs;
the processor observed `AW=2`, `W=2`, `B=2` at 235 ns, while the independent
core write/read also completed with two requests and ACKs. The final bench
assertion at 360 ns required `data_requests=2 and data_acks=2` and passed.
The executed bench's inherited final **report label** said
`data_requests=1 data_acks=1`; that label was stale, while its assertion and
DATA processor count check both required two. Only that report literal was
corrected afterward in source, without a second HDL run. The raw receipt and
its bench SHA `336a4fa607650457c1977ceb1ed070a0a325271416f591d9cefc7ab2f59b1a1a`
describe the executed pre-correction bytes. A pure comparison confirmed the
current generated bench SHA
`4388ff04d0a1ba5afd3be7e9e80853c21d66286d342cdc0e700d0040413bdcce`
differs only in that report literal.
Exact source, core, wrapper and bench SHA-256 pins, three argv arrays, raw
stdout/stderr, elapsed time and scratch size are retained in
`p4a-public-vhdl-dual-byte-lanes-2026-12-12.json`. Peak process RSS was
12,824 KiB and final scratch was 29,203 file bytes. The generated wrapper
SHA matched the accepted selected dual fixture
`67a9d02b7feacc689bf0bb44113aab4c9f99b66d80a26e155075eed475005371`.
P4-A remains Open.

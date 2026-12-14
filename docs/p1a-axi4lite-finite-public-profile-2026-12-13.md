# P1-A finite AXI4-Lite public selected profile

This source-only increment names one bounded capability of the existing
true-only generated AXI4-Lite adapter: the authored interface may include
`"axi4lite_capability_profile": "lite32-serial-okay-cancel-v1"` together
with `"decoupled_write_opt_in": true`, exact bus type `AXI-Lite` and
`memory_interface` `Single` or `Dual`. The profile means 32-bit address and
data, four byte strobes at word-aligned addresses, one outstanding transaction
per role, same-cycle or AW-before-W writes, serialized read and write within
each role, success responses, and a downstream sink that cancels pending
ACK on reset. Dual roles may progress independently. It does not promise
W-before-AW, overlapping same-role read/write, error response, burst/LAST,
wider width, unaligned address or a late untagged ACK after a fresh launch.
The [post-reset ACK identity review](p4a-axi4lite-sv-dual-post-reset-ack-identity-boundary-2026-12-12.md)
shows why that last case cannot be disambiguated at the current adapter pins.

The field is **optional** so historical explicit true opt-in configs and
commands continue to render the same selected bytes without claiming this
qualified profile. Omission and explicit false keep their existing default
behavior. A supplied profile requires true opt-in; only the exact string is
accepted. The selected authored interface wins by the existing SV
`interface_sv`/VHDL `interface` precedence. Top-level, unselected, false or
unpaired profile fields reject before staging. Explicit conflicting authored
requests for burst/LAST, widths/IDs, multiple outstanding operations,
W-before-AW, read/write overlap, unaligned access, errors or uncanceled late
ACK reject before staging. Overlay and typed routes remain excluded by the
existing opt-in preflight. The profile metadata is a caller declaration;
it does not prove arbitrary processor traffic conforms.

The change is confined to `main.py`'s existing public preflight. It does not
modify adapter HDL, instance rendering or compatibility commands. The new
[focused pure checks](../tests/test_p1a_axi4lite_capability_profile.py)
passed 25 cases, including one full public-route positive with byte-identical
profiled/unprofiled selected wrapper output and one public-route rejection
before source staging. Python syntax and diff checks passed. No simulator,
model or broad test suite ran for this source-only increment.

This is a finite support declaration, not P1-A or P4-A closure. Existing
active tests with literal `main.py` SHA pins require a mechanical current-pin
requalification before being rerun on this source; historical receipts must
retain their original hashes. The next directly missing executable case is
the public generated 32-bit AXI4-Lite **Single** cooperative pending-write
reset followed by a fresh read. Direct adapter reset and public Dual reset
receipts cannot by themselves prove the Single generated binding. Keep its
independent sink and no-stale-response oracle bounded. The frozen checklist,
ledger and 13 gate IDs are unchanged.

**Later selected-source ordering clarification, 2026-12-14.** The original
"does not promise W-before-AW" statement above describes the evidence
available when this profile was introduced. It is not a runtime exclusion:
the selected SV/VHDL adapters accept W before AW. The
[current-source P4-A review](p4a-eight-route-frozen-clause-review-2026-12-14.md)
records focused W-first and simultaneous AW/W executions with the selected
alignment guard enabled in both languages. The authored `w_before_aw` key
remains rejected as an unadmitted metadata request; that preflight rule does
not block legal live W-first traffic or assert that the selected adapter
rejects it. No config schema or production preflight was changed.

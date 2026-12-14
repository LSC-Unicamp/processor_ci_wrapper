# P4-C current selected AHB final-job requalification

Foundation `5bd4c54`, 2026-12-14. The earlier [prepared AHB receipt](p4c-ahb-prepared-final-jobs-2026-12-14.json)
remains pinned to `7209868` and is historical after two selected adapter
guard edits. This checkpoint ran fresh public `main.build_wrapper` final
jobs from isolated SV/VHDL roots and a fresh VHDL response pair. The
[new executed receipt](p4c-ahb-prepared-current-tip-2026-12-14.json),
SHA-256 `2dc326fa438d790d32b1f753ab9cdfbb0facbee9b27e86f463c200957ebc4e79`,
contains both current `wrapper-effective-job/v1` manifests and the paired
runtime stages. It does not replace the older artifact.

Preflight measured 13.86 GiB `MemAvailable` and 5.34 GiB free `/tmp`;
both selected source pins and GHDL/Verilator binary/version pins matched.
The script used a fresh scratch root, ran the two languages serially and
used Verilator `-j 1`. No Wrapper HDL job ran concurrently.

| Input or result | Older `7209868` | Current `5bd4c54` |
| --- | --- | --- |
| SV selected adapter SHA-256 | `a8c0e2308336f5f7ac20c5b1ebe3e3f4c44c050155e38dcbc9bf56da13d6f9ef` | `a4a642e3ab0aa94f13ebdd135855ffa0d98cd96ba46f2096e61f1144b02c2561` |
| VHDL selected adapter SHA-256 | `4d95535fa143ac93366ae53dfe69f6bc71f72c1b8ae418f4f8a02b6652b6d0d7` | `7b29b14b49fea7906d8c9b6b1e367079c6f8462b17df480bd909931d215080ba` |
| Selected core/config and wrapper | Same pinned per-language bytes | Same pinned per-language bytes; SV wrapper `97659c10…`, VHDL wrapper `7463735b…` |
| Public final argv/cwd and results | SV `[0,0]`; VHDL `[0,0,0]` | Normalized argv/cwd identical; SV `[0,0]`; VHDL `[0,0,0]` |
| VHDL paired response | `A5C31D72` pass, `A5C31D73` mutant fails | Same one-response oracle and first mismatch at event 0 `value`; runtime `[0,1]` |

The only changed public compile-input bytes are the selected SV and VHDL
adapter sources. The two changes introduce guards for selected SEQ
transfers and invalid size/alignment requests; the fixture issues a
valid aligned 32-bit NONSEQ SINGLE read, so the identical positive
result is consistent with the reviewed route. This is an observed
requalification, not a proof of the new guards' full behavior. The
generated wrapper and its typed `HRDATA`/`HREADY`/`HRESP` associations,
three true adapter generics, ordered source paths and memory-image absence
remain unchanged. The current receipt pins each current adapter byte hash
inside the public and independent pair manifests.

The current VHDL pair compiled the same staged candidate, selected core,
current adapter and independent bench once. Only runtime
`-gCORRUPT=false/true` changed. Both runs observed one held read request at
`0x1040` over three wait-edge samples and one offered response. The
positive `A5C31D72` completed with return 0; the one-bit mutant
`A5C31D73` first differed at response event 0's value and the core
asserted at 55 ns with return 1. All four compiled input hashes matched
before and after both runs, and promoted wrapper bytes matched the
staged candidate. Canonical source/config/adapter hashes matched before
and after each public build. The public family validator's positive marker
and the independent negative oracle are recorded separately.

This requalification sustains the [profile-scoped frozen P4-C closure](p4c-frozen-selected-ahb-profile-closure-2026-12-14.md)
on the new selected adapter pins. The frozen five-case API capture remains
argv-only, with historical final-job equality unavailable; named legacy
core comparisons retain their own evidence levels. P4-A/P4-B, wider VHDL
response behavior and CFG-02 publication remain separate.

Source-only verification on this checkout:

```text
python -m pytest -q tests/test_p4c_ahb_current_tip_requalification.py
2 passed
```

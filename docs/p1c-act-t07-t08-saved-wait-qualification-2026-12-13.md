# P1-C T07/T08 saved wait qualification — 2026-12-13

The frozen roadmap calls for fixed 1/2/5-cycle response delays (T07) and
seeded 0–10-cycle stalls with identical architectural and memory results
(T08). Six completed private CV32E40S `I-sw-00` receipts already existed,
but the public per-case command selected only the seeded baseline A hash.
Thus the other five could pass isolated tests without a reusable, exact
saved-receipt qualification result.

`tests/fixtures/p1c_act_wait_receipts.json` pins all six compressed receipts,
their raw-log archives, wait profiles and private top hashes. Its digest is
fixed in `scripts/p1c_act_wait_qualify.py`. Run:

```sh
python3 scripts/p1c_act_wait_qualify.py --output /tmp/p1c-waits.json
```

The saved-only command returns `directed`, `failed` with the first evidence
path, or `unsupported` for an unknown `--run` selection. It checks the pinned
ACT package, assembly, image, Sail signature and manifest through the existing
I-sw case oracle; reads every raw wait sample and replays the exact fixed or
seeded scheduler; pairs CORE/DATA grants with accepted responses; compares all
1,087 test-body instructions and 97 stores to the independent pinned Sail
trace; checks completed terminal and final RAM/GPR state; and requires
identical same-seed traces plus distinct alternate-seed timing with identical
architectural state. Selecting one `--run` still cross-checks all six before
reporting that run. The old signature is labeled smoke only.

The source-only replay returned `directed` for fixed1/fixed2/fixed5 and the
two repeated plus one alternate seeded receipts. All six have 530 accepted
DATA responses, matching scheduler grants and the same final architectural
state. Three focused tests passed, including changed archive and manifest
bytes and unsupported selection. No HDL, compiler or Sail execution ran.

These are pinned saved private ACT I-sw results. They do not establish a live
public capture for all T07/T08 profiles or qualify every wrapper topology and
memory profile. P1-C remains Open for the remaining frozen breadth and public
execution requirements. The frozen checklist and gate criteria were unchanged.

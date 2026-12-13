# Public saved T04 load qualification

The opt-in `scripts/p1c_act_qualify_case.py` now routes the four exact saved
`I-lb-00`, `I-lbu-00`, `I-lh-00` and `I-lhu-00` receipts through the existing
source-pinned subword extension and raw stdout load records. Each route checks
the immutable receipt and stdout hashes, selected ACT package/image/reference
pins, the pinned CV32E40S/Wrapper preflight, both compiler and run statuses,
each accepted DATA read against its RVFI load result and lane, accepted stores
against RVFI writes, all source-image/response values, replayed final RAM,
and terminal tohost 1. The public structured `directed` result remains separate
from signature-only smoke.

The four exact receipt SHA-256 values are:

| Case | Receipt SHA-256 | Loads checked | Raw capture status |
| --- | --- | ---: | --- |
| I-lb-00 | `d4d61986836a19f0e960079567041ac14a317531120bff0fe3ef4e602247f222` | 334 | `captured_nonpass` |
| I-lbu-00 | `d8ba918fa230e9283905a5cc75b1369d717a4f55d2fa1924c408f2e4ea7d2b1e` | 335 | `captured_completion` |
| I-lh-00 | `92576f362c497e10a285d629924281a6327811d8013e42dfa141d2bad1d4e688` | 322 | `captured_completion` |
| I-lhu-00 | `7cd88a92114b1b4cd9e7534f132ae1be720c98a2e2150617b4038f1a9fd0792d` | 323 | `captured_completion` |

The first I-lb report remains `captured_nonpass`: it recorded the old aligned
address/mask interpretation. The independent source-only replay applies the
corrected effective byte address and lane relation and finds no load result
mismatch. This public result does not rewrite or relabel the historical raw
receipt. A one-case invocation is:

```text
python scripts/p1c_act_qualify_case.py --case I-lb-00 --receipt docs/p1c-act-I-lb-00-subword-2026-12-13.json.gz --output /tmp/p1c-I-lb-public-result.json
```

The focused public route passed 7 pure tests, including a changed-receipt
negative for every T04 case; syntax and diff checks passed. This is an exact
saved profile, not a general live T04 mode or complete Phase 1 closure. The
frozen checklist and gate criteria are unchanged.

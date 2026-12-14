# P4-A selected AHB SEQ/SINGLE rejection — 2026-12-14

## Source-backed defect and narrow correction

At Wrapper foundation `7209868`, the declared
`ahb32-nonseq-single-okay-v1` SV/VHDL Single route enabled
`REQUIRE_VALID_HTRANS` and `SINGLE_ONLY_RUNTIME_GUARD`. The first gate
accepted either `HTRANS=NONSEQ (10)` or `SEQ (11)` when `HREADY=1`;
the second rejected only nonzero `HBURST`. Consequently a live
`HTRANS=SEQ, HBURST=SINGLE (000)` could start a Wishbone request and
receive OKAY despite the exact NONSEQ-only public profile. This is a
source deduction from [SV](../internal/ahblite_to_wishbone.sv) and
[VHDL](../internal/ahblite_to_wishbone.vhd), not a prior simulator result.

The selected-only guard now rejects that combination at a sampled idle
start, using the same already-established two-phase non-OKAY response and
IDLE rearm as the [burst guard](p4a-ahb-selected-single-runtime-guard-2026-12-14.md).
The new independent generated-wrapper fixture offers SEQ/SINGLE at
`0x1040`, observes error with `HREADYOUT` low then high, an IDLE
bubble, and a distinct NONSEQ/SINGLE read at `0x1080`. Its Wishbone
sink grants only after three valid samples at `0x1080`, rejects any
`0x1040` request or unsolicited write, checks one ACK and the returned
`0xA5C31D72` data, and bounds the run. The correction changes no
public preflight, generated association or legacy adapter default.
`HTRANS=BUSY (01)` is still ignored by the valid-transfer predicate
and has no explicit error response; other phase/width/stall combinations
remain outside this check.

The only P2-C validator changes are its two live adapter SHA-256 pins:

| Language | Before | After |
| --- | --- | --- |
| SV | `a8c0e2308336f5f7ac20c5b1ebe3e3f4c44c050155e38dcbc9bf56da13d6f9ef` | `cb61c70981aa05079bb05e0cf160a4ccbb244b5dfbd413ebe9f95b0f18b4a279` |
| VHDL | `4d95535fa143ac93366ae53dfe69f6bc71f72c1b8ae418f4f8a02b6652b6d0d7` | `91e194e4c7f166aff1fa9d6a0422869320870f270de2d13500a3568067a27443` |

Pure rendering kept the selected candidate hashes SV
`97659c1090ea307a65ad613055aaf573b1a7a409f2a49ed9e47902a955c4e1cb`
and VHDL
`7463735b0d01269fe1ad9bc1a969002e94f902d2d70f87b31db50f882351f449`.
Omitted-profile output hashes are byte-equal to foundation `7209868`:
SV `656847c5e1c8bc7cd0d22ed016ea6fc369d180c82f2dbeed3fc08516c3bd7f14`
and VHDL `4b1156b3176270775af32ddefb64fe85a2bd41ded7f8cca46d1bea77ffb90b9f`.

## Evidence inventory correction

The prior [eight-route feasibility review](p4a-eight-route-support-feasibility-2026-12-14.md)
understated three already accepted schedules. The
[generated AHB alternating receipt](p1a-ahb-public-alternating-2026-12-13.md)
already has SV/VHDL read–halfword-write–read with select `C`, three
delayed ACKs and exact order. The
[generated AHB write/reset receipt](p1a-ahb-public-write-reset-2026-12-13.md)
already checks a byte write with select `2` and pending-write reset in
both languages. The
[named AXI4-Lite VHDL Single reset receipt](p1a-axi4lite-profiled-vhdl-single-reset-2026-12-13.md)
already checks cooperative cancellation and a fresh read. These correct
the evidence inventory only; they do not modify the frozen P4-A clauses
or close its remaining profile-wide timing and unsupported-feature gaps.

## Execution and limits

Before the generated SEQ checks, `MemAvailable=14,665,100 KiB` and `/tmp`
had `5,729,320 KiB` free, above 12 GiB and 4 GiB. The one serial focused
command used isolated `TMPDIR` and `--basetemp` under
`/tmp/wrapper-p4a-ahb-seq-build`, `MAKEFLAGS=-j1`, Verilator `-j 1`, an
outer 300-second timeout and bounded per-tool timeouts:

```sh
TMPDIR=/tmp/wrapper-p4a-ahb-seq-build MAKEFLAGS=-j1 \
  /usr/bin/time -f 'wall_seconds=%e peak_rss_kb=%M exit=%x' \
  timeout --signal=TERM 300s python3 -m pytest -q -s \
  --basetemp=/tmp/wrapper-p4a-ahb-seq-build/pytest \
  tests/test_p4a_ahb_public_seq_guard.py
```

Both generated-wrapper cases passed: `2 passed in 5.45s`, timed command
`wall_seconds=5.73 peak_rss_kb=398936 exit=0`. The SV Verilator binary
and VHDL GHDL analysis/elaboration/run each completed the independent
SEQ error, zero-WB-before-recovery, IDLE rearm and distinct delayed-ACK
NONSEQ read oracle. The VHDL core also emitted its first-error,
error-completion and recovered-SINGLE markers exactly once. No legacy
default simulation, BUSY stimulus, broader stall sequence or other width
was run in this slice.

Before the directly implicated P2-C public promotion repeat,
`MemAvailable=14,656,460 KiB` and `/tmp` had `5,728,380 KiB` free. With
isolated `/tmp/wrapper-p4a-ahb-seq-p2c-build`, `MAKEFLAGS=-j1` and a
600-second outer bound, the unchanged two parameterized cases in
`tests/test_p2c_ahb_single_public_promotion.py` passed:

```text
2 passed in 10.74s
wall_seconds=10.94 peak_rss_kb=399904 exit=0
```

Each language ran two serial selected public promotions and the original
source-drift rejection that preserves the known-good output. The two
persisted SV candidates both hashed
`97659c1090ea307a65ad613055aaf573b1a7a409f2a49ed9e47902a955c4e1cb`;
the two VHDL candidates both hashed
`7463735b0d01269fe1ad9bc1a969002e94f902d2d70f87b31db50f882351f449`.
The validator's source, bench, candidate and result-marker pins and all
assertions stayed unchanged. Pure selected rendering, Python syntax and
`git diff --check` also passed.

This closes only the tested live SEQ/SINGLE rejection and subsequent
NONSEQ recovery schedule for both selected generated wrappers. Other
declared route and AHB phase/stall/error combinations remain open under
the frozen P4-A clauses; no gate or checklist status changes.

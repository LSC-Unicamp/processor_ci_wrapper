# P4-A selected AHB size and alignment rejection — 2026-12-14

## Defect and source change

After the [selected SEQ correction](p4a-ahb-selected-seq-rejection-2026-12-14.md),
the exact `ahb32-nonseq-single-okay-v1` generated route still admitted
`HTRANS=NONSEQ, HBURST=SINGLE` with unsupported `HSIZE` or misaligned
`HADDR`. The [SV](../internal/ahblite_to_wishbone.sv) and
[VHDL](../internal/ahblite_to_wishbone.vhd) adapters round every accepted
address down to a word. Their strobe tables produce zero for `HSIZE>010`
and odd-address halfwords, but produce full `1111` for a word even when
`HADDR[1:0]!=00`. Before this correction those cases launched a WB
request and could return OKAY. The public metadata preflight rejects an
authored `unaligned` capability, but it cannot constrain live pins.

The existing default-off `SINGLE_ONLY_RUNTIME_GUARD` now rejects a
sampled address when `wstrb=0000` or word `HSIZE=010` has nonzero
`HADDR[1:0]`. It uses the previously selected two-phase non-OKAY
response, launches no WB request, and requires an IDLE sample before a
new transfer. The guard remains false for legacy/default adapter users.
The correction does not alter public preflight, instance associations,
the accepted valid byte/halfword/word strobe table, or emitted wrappers.

The two live adapter pins in
[the staged AHB validator](../core/ahb_single_staged_validation.py) changed;
its source/bench/candidate/marker pins and assertions did not:

| Language | Prior SEQ source SHA-256 | Current source SHA-256 |
| --- | --- | --- |
| SV | `cb61c70981aa05079bb05e0cf160a4ccbb244b5dfbd413ebe9f95b0f18b4a279` | `a4a642e3ab0aa94f13ebdd135855ffa0d98cd96ba46f2096e61f1144b02c2561` |
| VHDL | `91e194e4c7f166aff1fa9d6a0422869320870f270de2d13500a3568067a27443` | `7b29b14b49fea7906d8c9b6b1e367079c6f8462b17df480bd909931d215080ba` |

## Generated independent-sink oracle

The new [focused test](../tests/test_p4a_ahb_public_size_alignment_guard.py)
uses the actual generated selected wrapper in each language. One synthetic
Processor presents these four addresses in order, with IDLE rearm samples
between the first three:

| Transfer | Expected selected behavior |
| --- | --- |
| Word `HSIZE=010` at `0x1041` | Non-OKAY response with READY low then high; zero WB requests. A normal launch would wrongly alias to `0x1040` with full select. |
| Halfword `HSIZE=001` at `0x1043` | Same rejection; zero WB requests. The source strobe table would otherwise be zero. |
| Unsupported `HSIZE=011` at `0x1040` | Same rejection; zero WB requests. The source strobe table would otherwise be zero. |
| Valid byte `HSIZE=000` at `0x1083` | One WB read at aligned `0x1080` with select `8`, held through three independent sink samples, one ACK, OKAY and read data `0xA5C31D72`. |

The sink rejects any request before the valid recovery, any wrong address,
strobe or direction, and duplicate or unqualified ACK. The VHDL core
reported three first-error and three completed-error markers and one
recovered-byte marker. The SV core's final phase and the bench's exact
WB sample/ACK counts gate the same sequence.

Before the focused run, `MemAvailable=14,767,948 KiB` and `/tmp`
had `5,727,892 KiB` free. The tests recheck the 12 GiB/4 GiB gates and
use isolated `TMPDIR`/`--basetemp` under
`/tmp/wrapper-p4a-ahb-size-build`, `MAKEFLAGS=-j1`, Verilator `-j 1`,
and a 300-second outer timeout:

```sh
TMPDIR=/tmp/wrapper-p4a-ahb-size-build MAKEFLAGS=-j1 \
  /usr/bin/time -f 'wall_seconds=%e peak_rss_kb=%M exit=%x' \
  timeout --signal=TERM 300s python3 -m pytest -q -s \
  --basetemp=/tmp/wrapper-p4a-ahb-size-build/pytest \
  tests/test_p4a_ahb_public_size_alignment_guard.py
```

Both generated-wrapper cases passed: `2 passed in 5.46s`; timed command
`wall_seconds=5.73 peak_rss_kb=401428 exit=0`.
Python syntax, pure selected render and diff checks passed. The selected
candidate hashes stayed SV
`97659c1090ea307a65ad613055aaf573b1a7a409f2a49ed9e47902a955c4e1cb`
and VHDL
`7463735b0d01269fe1ad9bc1a969002e94f902d2d70f87b31db50f882351f449`.

## P2-C current-source requalification and limit

Before the directly implicated unchanged two-language public promotion
test, `MemAvailable=14,562,068 KiB` and `/tmp` free
`5,684,504 KiB`. With a separate isolated
`/tmp/wrapper-p4a-ahb-size-p2c-build` root, `MAKEFLAGS=-j1` and a
600-second outer timeout, the two parameterized cases in
`tests/test_p2c_ahb_single_public_promotion.py` passed:
`2 passed in 10.75s`,
`wall_seconds=11.03 peak_rss_kb=399664 exit=0`. Each language
performed two serial public promotions with the same candidate SHA above
and source-drift failure that preserved the known-good output. No
validator assertion was loosened.

This establishes three specific rejected invalid address/size cases and
one subsequent valid byte recovery under a selected generated wrapper per
HDL. It does not qualify every byte/halfword/word address, every HREADY
phase, a general error protocol, other widths, BUSY, legacy defaults or
the remaining seven declared routes. The frozen P4-A gate remains open.

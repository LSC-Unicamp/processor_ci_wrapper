# P4-A selected AHB SINGLE runtime burst guard — 2026-12-14

## Scope and response contract

This finite slice starts from Wrapper foundation `4b00a42`. The public
`ahb32-nonseq-single-okay-v1` preflight already rejects an *authored* burst
capability but cannot constrain the Processor's live `HBURST` pin. The
generated selected route now forwards a dedicated
`SINGLE_ONLY_RUNTIME_GUARD=true` parameter in SV and VHDL, after the exact
public profile preflight. The adapter parameter defaults to false. Direct
generation with only the older `ahb_single_opt_in` option does not enable
the new guard; omitted and false public routes keep their old emitted bytes.

The bounded local response contract is:

| Edge/state | Selected nonzero `HBURST` behavior |
| --- | --- |
| Sampled valid address with `HREADY=1` | No WB request; `HRESP=01` and `HREADYOUT=0` after the edge. |
| Next edge | Remain free of WB requests; `HRESP=01` and `HREADYOUT=1` for the completion cycle, independent of `wb_ack`. |
| Following edge | Clear `HRESP` to OKAY. Suppress another acceptance until an IDLE `HTRANS=00` is sampled while idle. A later distinct NONSEQ SINGLE can then start. |
| Reset | Clear the rejection response, rearm latch, active state and WB request. |

`01` is the non-OKAY value chosen for this adapter's two-bit `HRESP`
port. The two visible response phases and IDLE rearm are a bounded
fail-closed behavior for the selected fixture, not a claim of general AHB
error compliance. In particular, SEQ/BUSY, back-to-back transfers without
an IDLE sample, other sizes/widths, write-data phase and external late ACK
handling remain unqualified.

The guard checks `HBURST` only at a newly sampled transfer. It is deliberately
separate from `HOLD_SINGLE_REQUEST` and `REQUIRE_VALID_HTRANS`; those
existing options do not imply a SINGLE-only policy for direct users. The
legacy default still follows the old source-labeled burst path.

## Source and generated binding

`main.py` passes the new generation option only when its selected AHB
preflight returns true for the exact profile. `core/make_wrapper.py` requires
the new option to accompany `ahb_single_opt_in` and emits one new adapter
parameter in the selected instance. `core/ahb_rendered_binding.py`
requires that exact parameter/value in the rendered SV or VHDL association
set. Both adapters skip WB launch for a sampled nonzero burst, produce the
two-phase error and gate reacceptance until IDLE. The existing Wishbone
response path is untouched for SINGLE.

The live `core/ahb_single_staged_validation.py` candidate and adapter pins
were refreshed after two independent pure-generation methods produced the
same new candidate bytes. Its source, bench and result marker pins and all
validation assertions remain unchanged:

| Pin | Before at `4b00a42` | After |
| --- | --- | --- |
| SV candidate | `878c866806589e6657a141f86b1266c152d1855bc588f6cc3aab86143932f77d` | `97659c1090ea307a65ad613055aaf573b1a7a409f2a49ed9e47902a955c4e1cb` |
| SV adapter | `3b06301c777b5a22bb6664c5286995380807b584b5c475b6c0ea5a684560fe9d` | `a8c0e2308336f5f7ac20c5b1ebe3e3f4c44c050155e38dcbc9bf56da13d6f9ef` |
| VHDL candidate | `4e8096e9ce305bd28d20be3eb7307ec381eb3433c536cd42483dfad4d2350546` | `7463735b0d01269fe1ad9bc1a969002e94f902d2d70f87b31db50f882351f449` |
| VHDL adapter | `354213014882a0ccd4e062ef35e980a6db62b6e257eb10176914b2f04f90bebb` | `4d95535fa143ac93366ae53dfe69f6bc71f72c1b8ae418f4f8a02b6652b6d0d7` |

For omitted selection, generated SV stayed
`656847c5e1c8bc7cd0d22ed016ea6fc369d180c82f2dbeed3fc08516c3bd7f14`
and generated VHDL stayed
`4b1156b3176270775af32ddefb64fe85a2bd41ded7f8cca46d1bea77ffb90b9f`,
byte-for-byte equal to foundation `4b00a42` with the same pure fixture.
The focused public profile test also checks omission and selected parameter
presence; it passed `10 passed in 1.18s`. Python compilation and
`git diff --check` passed.

## Bounded independent-sink runs

Before the HDL work, `MemAvailable=14,576,312 KiB` and
`/tmp` available `5,901,504 KiB`, above the required 12 GiB and 4 GiB.
The SV and VHDL runs each rechecked those thresholds in the test. They used
isolated `TMPDIR=/tmp/wrapper-p4a-ahb-single-runtime-guard-build`,
`MAKEFLAGS=-j1`, and Verilator `5.054` or GHDL `6.0.0`. The SV compile
also passed `-j 1`; the VHDL analysis/elaboration/run used an isolated
`--workdir`. Both test cases used a generated public wrapper and a synthetic
Processor with an initial nonzero `HBURST`, an IDLE recovery bubble and a
distinct SINGLE at address `0x1080`. Their independent WB sinks issued one
ACK only after three observed request samples at `0x1080`, checking zero
burst grants, no unsolicited write, one final read value `0xA5C31D72`,
and no duplicate request within the bounded run.

| Invocation | Exact result |
| --- | --- |
| `python3 -m pytest -q -s tests/test_p4a_ahb_public_burst_guard.py -k 'not True'` | Selected SV: `1 passed, 1 deselected in 5.19s`; timed command `wall_seconds=5.44 peak_rss_kb=399120 exit=0`. |
| `python3 -m pytest -q -s tests/test_p4a_ahb_public_burst_guard.py -k True` | Selected VHDL: `1 passed, 1 deselected in 0.30s`; timed command `wall_seconds=0.58 peak_rss_kb=62668 exit=0`. The core emitted one each of first error, completed error and recovered SINGLE markers. |

The initial SV compile-only attempt failed with missing memory macros because
the new fixture omitted `-DSIMULATION`; its pytest reported one failure,
one deselection in 0.19s and `wall_seconds=0.45 peak_rss_kb=48308 exit=1`.
Adding only that flag yielded the passing selected SV run above. No protocol
claim derives from the failed compile.

An additional digest-generation attempt accidentally called ordinary
`main.build_wrapper` without mocking its generic signature simulator. It
ran that generic Verilator job and failed in the fixture core on an AHB read
response mismatch (`BUS:R,0x00001040,...`). It was not the selected
independent-sink oracle and supplies no guard verdict. The candidate digest
was then generated with `simulate_to_check` mocked; its bytes matched the
separate pure-render result in both languages. The staged validator was not
rerun after its live pin refresh because the bounded HDL budget had already
been used.

The historical stalled-burst negative fixture remains pinned to the prior
adapter SHA and is not relabeled as a current-source result. The frozen P4-A
gate remains **In progress**; this is one runtime exclusion and recovery
schedule, not a complete AHB support matrix or a wider protocol closure.

## P2-C selected public promotion requalification

After the guard commit `33bc045`, the unchanged
`tests/test_p2c_ahb_single_public_promotion.py` was run with exactly its two
parameterized cases. Immediately before the run, `MemAvailable=14,542,860 KiB`
and `/tmp` available was `5,900,548 KiB`. `TMPDIR` and pytest's `--basetemp`
were isolated under `/tmp/wrapper-p4a-ahb-p2c-requal-build`; `MAKEFLAGS=-j1`
was set, the SV validator itself used Verilator `-j 1`, and an outer
`timeout --signal=TERM 600s` bounded the command:

```sh
TMPDIR=/tmp/wrapper-p4a-ahb-p2c-requal-build MAKEFLAGS=-j1 \
  /usr/bin/time -f 'wall_seconds=%e peak_rss_kb=%M exit=%x' \
  timeout --signal=TERM 600s python3 -m pytest -q -s \
  --basetemp=/tmp/wrapper-p4a-ahb-p2c-requal-build/pytest \
  tests/test_p2c_ahb_single_public_promotion.py
```

Result: `2 passed in 11.07s`; timed command
`wall_seconds=11.35 peak_rss_kb=399828 exit=0`. The test performs two serial
selected public promotions and source-drift rejection with preservation of
the existing output for each language. Both persisted SV candidate wrappers
hashed `97659c1090ea307a65ad613055aaf573b1a7a409f2a49ed9e47902a955c4e1cb`;
both VHDL candidates hashed
`7463735b0d01269fe1ad9bc1a969002e94f902d2d70f87b31db50f882351f449`.
These equal the refreshed live pins above. No assertions, production source,
or historical receipt pins changed for this requalification.

# P4-A public Vex first-line phase qualification — 2026-12-14

## Source and oracle decision

At Wrapper foundation `5bd4c54`, the exact pinned public VexRiscv
Wishbone Dual `SIMULATION` staged fixture already contained an
independent instruction sink. On each of its first eight request starts,
it checked the CPU word address `0x20000000..07`, translated WB byte
address `0x80000000..1c`, SEL `f`, no write, BTE `00`, and CTI
`010` for seven beats then `111` for the eighth. At each CPU ACK,
it also checked the word address, CTI and returned instruction. Thus
the earlier [eight-route range review](p4a-eight-route-runtime-range-after-ahb-guards-2026-12-14.md)
understated the public phase oracle; it was **not** missing wholesale.

The actual narrow gap was between request-start and ACK. The pinned
[fixture](../core/fixtures/vexriscv_dual_store_load_tb.sv) held and
compared the translated byte address, data, SEL and WE over three
independent falling-edge sink samples, but did not compare the CPU word
address or CTI/BTE on the two later samples. It now captures those
three sidebands at the first sample and rejects any change before the
sink's third-sample ACK. When the eighth checked CPU instruction ACK
occurs, it emits one exact first-line phase marker with terminal word,
byte, CTI and BTE. The production
[staged validator](../core/vexriscv_dual_staged_validation.py) requires
exactly one such marker in addition to its existing fixed
store/load-count and final-state verdict. It reports the marker as
`instruction_phase`; no prior assertion was removed or weakened.

Only the live fixture bench pin changed, from
`57db5489aeca16e2262491fe14e8fe332ef5c9caa14f5168a5426797247cecb0`
to
`30f76d908f705c168530856308fed7201874359c5218d2277f160b8133b8ddea`.
The selected original RTL SHA-256 remains
`465818cbe2ff15dce9fc73f1508b9513eb5eefdaa8700ed75757ca7001167b8f`;
the endpoint stays
`c47db3fb7c8fbd87c5371a1cc60b868fd81b9a5de59f208a0445b9ab2ff3a540`;
and the promoted candidate stays
`af1499bc47f9de177a48ba4a9c47745db7d82923ae5cee4152602a5838547a22`.
No wrapper generator, endpoint, selected source, config, program image or
default command changed.

## One exact public run

The new [focused test](../tests/test_p4a_vex_public_instruction_phase.py)
calls `main.build_wrapper` once with the existing exact selected Vex
public route and `vexriscv_dual_validate=True`. It captures the actual
staged validator report and transient run output before public
promotion cleans its candidate directory. It requires the unchanged
candidate digest, the first-line phase marker and the existing
store/load success verdict.

Immediately before the HDL run, `MemAvailable=15,166,728 KiB` and
`/tmp` had `5,596,320 KiB` free, above the 12 GiB/4 GiB gates.
The one job used isolated
`TMPDIR=/tmp/wrapper-p4a-vex-phase-build` and
`--basetemp=/tmp/wrapper-p4a-vex-phase-build/pytest`,
`MAKEFLAGS=-j1`, the production validator's Verilator `-j 1`,
and a 300-second outer timeout:

```sh
TMPDIR=/tmp/wrapper-p4a-vex-phase-build MAKEFLAGS=-j1 \
  /usr/bin/time -f 'wall_seconds=%e peak_rss_kb=%M exit=%x' \
  timeout --signal=TERM 300s python3 -m pytest -q -s \
  --basetemp=/tmp/wrapper-p4a-vex-phase-build/pytest \
  tests/test_p4a_vex_public_instruction_phase.py
```

Result: `1 passed in 6.60s`;
`wall_seconds=6.89 peak_rss_kb=399688 exit=0`. The captured output
contained exactly one
`VEX_PUBLIC_I_LINE_PHASE_PASS beats=8 last_word=20000007 last_byte=8000001c cti=111 bte=00`
and the unchanged
`VEX_PUBLIC_DATA_PASS i_req=8 i_ack=8 d_req=2 d_ack=2 cpu_d=2 wb=1 exec=1 stored=0000002a`.
The promoted wrapper hash was the pinned candidate digest above.
Python syntax and diff checks passed.

This qualifies one public selected first instruction line with three
stable sink samples per beat, byte-address translation, CTI/BTE phase,
eight ordered CPU responses, and the fixed data store/load program
under an error-free independent-sink contract. It does not prove other
cache lines, varied wait counts, reset during a request, ERR handling,
different SEL masks, or a general Vex Wishbone burst policy. The
frozen P4-A gate remains open.

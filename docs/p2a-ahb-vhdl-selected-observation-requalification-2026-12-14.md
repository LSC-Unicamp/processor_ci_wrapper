# Selected AHB Single VHDL observation requalification

Foundation: Wrapper `ce53fb2`. This is a finite public-route check of the
selected 32-bit AHB Single fixture after the VHDL casefold correction. It does
not qualify AHB runtime behavior or close frozen P2-A.

## Pinned inputs and resource gate

| Input at `ce53fb2` | SHA-256 |
| --- | --- |
| `main.py` | `dd1ce48511aa1835d55ccf653f97ff21d7f9434f77c4f8499646f471dc122054` |
| `core/make_wrapper.py` | `c970970c6c0abbb8af6cf77b7fb8de513f0a3e8fa3881f533d1f3b2855c07117` |
| `core/ahb_selected_observation.py` | `f180d5880f5f56f11cb297ccd4fe949205c70b1e5f9233e825be9e7eac0bf064` |
| `core/ghdl_port_evidence.py` | `b6eaa66ff8459d0cd9b4817bbb669dba08418521ddeba70e24bee4ed01f697db` |
| `tests/test_p1a_ahb_public_profile.py` | `0fbdb821ceef23c57dd5207645eb79eb7441fa14abb6760bd2efaae092b56746` |
| Test-created `source/core.vhd` | `d8e22a3ea9da832203ec9e1fc79b177887f64971901a5d4ca3a37643c329b699` |

Immediately before the run, MemAvailable was 15,352,084 KiB and free `/tmp`
space was 10,104,901,632 bytes, exceeding the required 12 GiB and 4 GiB.
The installed tools reported GHDL 6.0.0 and Verilator 5.054.

## One selected public invocation

From the isolated `ce53fb2` worktree, the only test invocation was:

```sh
PYTEST_ADDOPTS=--basetemp=/tmp/p2a-ahb-vhdl-requal-ce53fb2/pytest \
TMPDIR=/tmp/p2a-ahb-vhdl-requal-ce53fb2 \
/usr/bin/time -f 'elapsed_s=%e peak_rss_kib=%M' \
  -o /tmp/p2a-ahb-vhdl-requal-ce53fb2/time.txt \
  python -m pytest -q \
  'tests/test_p1a_ahb_public_profile.py::test_selected_ahb_profile_forwards_both_guards[True]'
```

The test passed: `1 passed in 0.20s`; outer elapsed time was 0.49 s and peak
process RSS was 61,772 KiB. The isolated run directory occupied 6,716 bytes
(`du -sb`), of which the pytest-created config, core and generated wrapper
totaled 5,812 bytes. The emitted `fixture.vhd` was 4,631 bytes with SHA-256
`4e8096e9ce305bd28d20be3eb7307ec381eb3433c536cd42483dfad4d2350546`.
The saved stdout, stderr and GNU Time files have SHA-256
`93c97c10af4fc8b54296201243c032c5e8295479ca6b4adc06019033d6f9e282`,
`dae1fbf41c2158a4e91708e4e775734d16a84bc256cd0dc9460d46080e52d504`,
and `598064c4e0160e5d6240c6eaba1437add9a217285fbefacd89b6b5170896127e`.
Stderr contains only pytest-asyncio's fixture-loop-scope deprecation warning.

The public route observes the single regular VHDL source before rendering.
`observe_vhdl_top` calls `ghdl file-to-xml --std=08 <absolute core.vhd>`, then
`ghdl --synth --std=08 --out=verilog <absolute core.vhd> -e fixture_core`;
the synthesized port widths are checked with Verilator `--json-only` using
temporary generated paths. These subordinate commands are determined from the
pinned observer code; their individual stdout and elapsed time were not saved.
The successful selected admission requires the GHDL original-port and
synthesized-port checks, exact 13-port AHB profile, one-bit clock/reset, and a
unified-role receipt with `physical_storage='unknown'`. The test also confirms
that the emitted wrapper forwards `HOLD_SINGLE_REQUEST=true` and
`REQUIRE_VALID_HTRANS=true`, with signal declarations before `begin`.

The test mocks `process_vhdl` and `simulate_to_check`; it is not generated
wrapper compilation or AHB bus execution. The earlier grouped-declaration
observer failure and casefold rejection remain recorded in the preceding
checkpoint. This invocation is the first successful selected VHDL public
observation after those corrections. Frozen P2-A remains Open for other
declared public profiles and its broader protocol/topology criteria.

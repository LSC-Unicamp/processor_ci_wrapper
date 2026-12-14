# Named AXI4-Lite Dual selected-top observation

Foundation: Wrapper `6bf37e5`. The public generated SV and VHDL routes now
require fresh selected-top port evidence when the authored interface selects
`decoupled_write_opt_in=true`, `memory_interface=Dual`, and
`axi4lite_capability_profile=lite32-serial-okay-cancel-v1`. Unprofiled true,
omitted/false, and Single retain their prior routes. The named simple AXI4
Dual profile is separate and remains outside this slice.

The selected source must be one regular unprepared file without extra flags,
include directories, or generic/parameter overrides. SV includes are
rejected. Verilator JSON for SV, or GHDL semantic XML plus synthesis and
Verilator JSON for VHDL, observes the *full original* top before rendering.
The existing AXI4-Lite detector checks the unmodified observation's fresh
source hash/command and complete primary 19-pin signature. The Dual admission
then checks the same 40-port observation against every primary and `DATA_`
name, direction and width plus one-bit input clock/reset. It rejects extras,
missing ports, and case-colliding duplicates. No partial or fabricated tool
observation is used for protocol classification.

The receipt reports `observed_distinct_cpu_endpoints`: 19 primary/core pins
are `other`, 19 `DATA_` pins are `data` by the selected generated Dual adapter
wiring, with `instruction` empty and `physical_storage='unknown'`. This proves
separate CPU bus endpoints for the fixture, not instruction-only traffic on
the primary bus, a physical RAM count, or protocol runtime behavior. An
authored `two_memory=false` is reported as a role disagreement, not silently
reinterpreted as storage topology.

## Bounded evidence

Two pure controls passed: a prepared source rejects before any tool call;
a stale full-record source pin rejects despite synthetic exact ports. One SV
and one VHDL named public observation ran serially, each in its own root and
under GNU Time with one focused `python -m pytest -q` node. Both selected
nodes mock later HDL processing and generated-wrapper validation; the
selected-top Verilator/GHDL observers are real. Two existing omitted/false
Dual byte-compatibility checks passed separately.

| Selected node suffix in `tests/test_p2a_axi4lite_dual_selected_observation.py` | Result | Outer elapsed | Peak RSS | Root bytes |
| --- | --- | ---: | ---: | ---: |
| `test_public_named_dual_observes_before_render[False]` | 1 passed in 0.14 s | 0.36 s | 47,484 KiB | 14,929 |
| `test_public_named_dual_observes_before_render[True]` | 1 passed in 0.22 s | 0.48 s | 62,912 KiB | 14,388 |

The respective isolated roots were `/tmp/p2a-axi4lite-dual-sv-6bf37e5`
and `/tmp/p2a-axi4lite-dual-vhdl-6bf37e5`. The invocation used
`PYTEST_ADDOPTS=--basetemp=<root>/pytest`, `TMPDIR=<root>`, and
`/usr/bin/time -f 'elapsed_s=%e peak_rss_kib=%M'` around each exact pytest
node. Immediately before SV, MemAvailable was 15,049,992 KiB and free `/tmp`
was 9,718,509,568 bytes; before VHDL, 15,330,232 KiB and 9,718,476,800
bytes. Both pass the required 12 GiB and 4 GiB gates.

The SV selected core and emitted wrapper SHA-256 values were
`7eda6b376feaf0977d20da1b31af695bd926c0f08cc40d96c70e2e1f6038d347`
and `bf961c3a905fe954fe1f86cf7537473d5981dd0d90849e29cc9fa9599daba6ba`.
The VHDL selected core and wrapper hashes were
`bb29aa781ebc11131d4cc4f50aea69ae4eafcda3baec864c5dbd7aab1cefb2c7`
and `ca88a7f68972c59bed8f8461b345f63c61cecbbafc719719a1e21c66fe4843e7`.

P2-A and parent Phase 2 remain Open under the unchanged frozen criteria.

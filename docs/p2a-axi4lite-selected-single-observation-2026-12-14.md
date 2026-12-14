# Named AXI4-Lite Single selected-top observation

Foundation: Wrapper `9f856a8`. The selected public generated SV and VHDL
routes now require an observed CPU-side interface when
`decoupled_write_opt_in=true`, `memory_interface=Single`, and
`axi4lite_capability_profile=lite32-serial-okay-cancel-v1`. Omitted and
explicit-false selection, unprofiled true compatibility, and Dual retain
their previous route. Those routes gain no P2-A qualification here.

The check runs before rendering. It accepts exactly one regular authored
source, no preparation, include directories/extra flags, or generic/parameter
overrides. SV source text with a `` `include`` directive is rejected.
Verilator JSON for SV, or GHDL semantic XML plus synthesis and Verilator JSON
for VHDL, must report the complete 19-pin 32-bit AXI4-Lite master signature
and exactly two additional one-bit input ports, `clk_i` and `rst_ni`. The
protocol detector separately identifies `axi4-lite/axi4lite-master32` from
fresh source hashes and tool command paths. The admission compares all 21
names, directions and widths, then records one unified CPU bus role and
`physical_storage='unknown'`. VHDL names are compared case-insensitively.
Authored `two_memory=true` conflicts with this Single role and is rejected.
No RAM count or transaction behavior is inferred from port shape.

## Bounded verification

Only the two pure rejection controls, one selected SV public observation,
one selected VHDL public observation, and two directly implicated compatibility
checks ran. The pure controls passed (2/2): a prepared source is rejected
before tool invocation, and stale source bytes reject an otherwise exact
synthetic port record. The compatibility checks passed (2/2): omitted and
false SV output remain byte identical, and the existing unprofiled VHDL
selection retains its pinned output.

Before the serial SV invocation, MemAvailable was 15,393,264 KiB and free
`/tmp` space was 10,019,184,640 bytes. Before VHDL, they were 15,478,216
KiB and 10,019,151,872 bytes. Both exceed the required 12 GiB and 4 GiB.
The separate isolated run roots were
`/tmp/p2a-axi4lite-sv-observed-9f856a8` and
`/tmp/p2a-axi4lite-vhdl-observed-9f856a8`. Each ran exactly one focused
`python -m pytest -q` node under `/usr/bin/time -f 'elapsed_s=%e peak_rss_kib=%M'`
with its own `PYTEST_ADDOPTS=--basetemp=.../pytest` and `TMPDIR`. The exact
pytest node IDs were
`tests/test_p2a_axi4lite_selected_observation.py::test_public_named_single_observes_before_render[False]`
and
`tests/test_p2a_axi4lite_selected_observation.py::test_public_named_single_observes_before_render[True]`:

| Public test node suffix | Result | Outer elapsed | Peak RSS | Run-root bytes |
| --- | --- | ---: | ---: | ---: |
| `test_public_named_single_observes_before_render[False]` | 1 passed in 0.14 s | 0.43 s | 48,232 KiB | 9,972 |
| `test_public_named_single_observes_before_render[True]` | 1 passed in 0.22 s | 0.49 s | 62,092 KiB | 7,986 |

Both nodes are in `tests/test_p2a_axi4lite_selected_observation.py`. The
SV core and emitted wrapper SHA-256 values were
`78b911b8ec53ba16d2e298f49c506067407e653c77897f0208a83f50b000a8d3`
and `7b8afa4492c5d8009864ef557e079b3a78b57baa1e3f1133e621fa4b6c0fec7c`.
The VHDL core and emitted wrapper hashes were
`003853ec59de7c6c79c230af03e2b393fd1f439d41a86fe0fd9bde060bb60689`
and `aea40a6c41323e6cce83ccb85c100759933684a36a91849ed708de6de3cfdd12`.
The generated wrapper contains the selected `DECOUPLED_WRITE_OPT_IN` parameter
or generic. The test mocks HDL processing and the later generated-wrapper
validator; actual GHDL/Verilator *port observation* executes, but there is no
AXI transaction simulation in this checkpoint.

The older output-byte comparison initially rejected its synthetic one-port
core under the new admission. Its admission is now mocked only for that byte
comparison, and the corrected focused control passed (1/1). The new 21-port
public tests above exercise actual selected admission independently.

The new admission is a finite selected public profile, not a general
AXI4-Lite interface recognizer. Its source freshness is checked during tool
observation; the normal pre-render to final-promotion time interval remains
outside this observation. P2-A and parent Phase 2 remain Open under the
unchanged frozen criteria for other selected public profiles.

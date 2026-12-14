# Named simple AXI4 Dual selected-top observation boundary

Foundation: Wrapper `e00bf31`. This slice adds a finite pre-render admission
for the authored `simple32-id4-onebeat-okay-v1` true Dual public route. It
requires the original complete selected-top tool record: 21 primary `AXI_*`
ports, 21 independent `DATA_AXI_*` ports, and one-bit input `clk_i`/`rst_ni`
(44 exact ports). A current source hash and observer argv are checked before
classification as `simple-axi4`; missing, added, changed, duplicate or
case-colliding names fail closed. The topology receipt marks primary/core
ports `other`, `DATA_AXI_*` ports `data`, and `instruction` empty. It reports
distinct CPU endpoints and `physical_storage='unknown'`; neither primary
instruction-only traffic nor a physical RAM count is inferred.

The selected SV source shape is one regular unprepared core with no includes,
extra flags or parameter overrides. The selected VHDL public shape requires
one regular core plus the exact bundled
`internal/axi4_to_wishbone.vhd` path at SHA-256
`00cee624907a333161aa1b5709f35a0d1b72b32c966cdac654cfc8ee415ddf08`.
The GHDL observer reads the selected core; the separate existing public
preflight requires that pinned adapter in the authored compile set. The
omitted/false and Single routes remain on their prior paths.

## Bounded results

Two original pure controls passed before tool work: prepared source rejects
before observation, and a stale full-record pin rejects. One selected SV
public invocation passed (`1 passed in 0.15s`; outer 0.42 s, peak RSS
49,004 KiB). The source SHA-256 was
`9fc70ff46389e988bc2d44e538da0382bda90f7a878e7e43df8eb4e8c05a935b`;
the emitted wrapper SHA-256 was
`a94272cb61bbd199800f024c0ed7a1b9640e3ccf8ccc4802404c562ed18c7efd`.
The SV run root `/tmp/p2a-simple-axi4-dual-sv-e00bf31` occupied 19,589
bytes after completion. Its saved stdout hash is
`976ea3fe6dfa65b827ec05fc16bf49cec94d3fda3b2d6ad4719708e74a38b32d`.

The first and only selected VHDL public invocation failed at the *existing*
`_preflight_vhdl_axi4_dual_source` boundary: `selected VHDL AXI Dual requires
exactly one pinned adapter source`. The initial test config listed only
`fixture_core.vhd`. Execution reached this later boundary after the new
44-port selected-top observation hook returned `admitted`, but no generated
VHDL wrapper or complete public result was produced. The failed invocation
took 0.55 s with 68,668 KiB peak RSS; its run root
`/tmp/p2a-simple-axi4-dual-vhdl-e00bf31` occupied 16,929 bytes. The selected
VHDL core SHA-256 was
`d1e70018f71682697fb25ce0fe375316ab9f32544ac5a160c98ffbdb8b6ea85f`;
the saved pytest stdout hash is
`b9c19fa39a04e002a39f7bd71e7e77a41d34bc483feb9f87bb23aafccb824917`.

Both runs used separate roots and exactly one focused
`python -m pytest -q tests/test_p2a_simple_axi4_dual_selected_observation.py::test_public_selected_dual_observes_before_render[False/True]`
node, with `PYTEST_ADDOPTS=--basetemp=<root>/pytest`, `TMPDIR=<root>` and
GNU Time `elapsed_s=%e peak_rss_kib=%M`. Before SV, MemAvailable was
15,419,792 KiB and free `/tmp` was 9,632,612,352 bytes; before VHDL,
15,245,244 KiB and 9,632,575,488 bytes. Both pass the 12 GiB/4 GiB gates.

The exact VHDL config and helper source shape were then corrected to include
and hash the pinned adapter. A new pure adapter-shape rejection control and
the two prior pure controls passed (3/3); syntax and diff checks passed. No
second selected VHDL tool or public invocation ran. The corrected VHDL
public route remains **unverified** pending a separate bounded requalification.
The selected public tests mock later HDL processing and generated-wrapper
validation, so neither result is AXI transaction evidence. P2-A and parent
Phase 2 remain Open under the unchanged frozen criteria.

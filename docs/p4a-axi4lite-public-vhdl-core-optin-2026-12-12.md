# Public VHDL AXI4-Lite core opt-in selection

Date: 2026-12-12. This bounded slice starts from clean Wrapper foundation
`af5a7d6cf5be6b30ff54dcee33f0cda873f001bd`. It extends the accepted
authored `decoupled_write_opt_in` Boolean from the public SV core-only route to
the VHDL core-only route. P2-B and P4-A remain Open.

The pre-staging check still requires a selected authored `AXI-Lite` / `Single`
interface. It rejects wrong JSON types, incomplete or wrong bus/topology
metadata, unselected copies of the field, and overlay or typed routes. A
selected true value reaches `generate_wrapper`, which adds exactly one
`DECOUPLED_WRITE_OPT_IN => true` association to the VHDL core adapter's
generic map. It is not a Processor generic. Direct callers still reject a
true value on another bus or dual-memory topology.

In the fixed public VHDL fixture, omission and explicit false both render
5,294 bytes with SHA-256
`16af3eac944feeda7480783ed47c5205cb50dff0a4c6bb1cdcbbc9ea5cfba70c`.
That hash also matches the unchanged foundation renderer. True renders 5,330
bytes with SHA-256
`aea40a6c41323e6cce83ccb85c100759933684a36a91849ed708de6de3cfdd12`.
The core instance remains after architecture `begin`, and its 19 adapter
signals remain in the declarative region.

The focused pure public-route tests passed **35 cases** with the one HDL case
deselected. The single authorized generated-wrapper GHDL analysis,
elaboration and short idle simulation passed and printed
`GENERATED_VHDL_CORE_SMOKE_PASS`. It used `ghdl -a --std=08` on the unchanged
VHDL adapter, fixture core, generated wrapper and testbench, followed by
`ghdl -e --std=08 tb` and `ghdl -r --std=08 tb --stop-time=20ns`. The analysis
peak process RSS was 7,392 KiB and final scratch usage was 8,952 bytes.
MemAvailable exceeded 12 GiB and `/tmp` free space exceeded 4 GiB at launch.
The focused test pins all five production inputs by SHA-256.

This proves selected generic forwarding and generated VHDL syntax for one
idle 32-bit core fixture. Standalone adapter timing is covered by separate
bounded tests; this generated-wrapper run does not qualify a write/read
transaction, dual-memory selection, other widths, broader AXI4-Lite behavior,
or a phase/milestone closure.

## Serial integration requalification

The production slice was integrated on clean foundation
`799d55d428bdc6b832bb4443e4aebbd9aa5c7b48` after the separate P2-B
feedback-width and P2-C regular-source guards changed `core/make_wrapper.py`
and `main.py`. Only the two stale test pins were updated to their integrated
SHA-256 values: `main.py`
`2af8e4e6430487a697cd24b79aa2559c418a4565218326f83c7325c3fd3263e4`,
and `core/make_wrapper.py`
`60b73c7aef0254479c8f63a497cbdf5aaebd2427982d56c33c4a7feaaaf1dcc0`.
The other three pinned production files did not change. The generated
omitted, false and true byte lengths and hashes above remained identical.

The focused pure SV/VHDL public-route checks passed 35 cases with the HDL
case deselected. At launch, MemAvailable was 23.29 GiB and `/tmp` free space
was 15.00 GiB. One fresh, isolated GHDL analysis, elaboration and idle run
passed `GENERATED_VHDL_CORE_SMOKE_PASS`; analysis peak process RSS was
7,620 KiB and final scratch usage was 8,959 bytes. This requalifies the same
one-fixture syntax and selection boundary without extending its protocol
or milestone claim.

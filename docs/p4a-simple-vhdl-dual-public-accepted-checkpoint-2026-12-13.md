# Generated VHDL simple AXI4 Dual selected handshake checkpoint

Foundation: `58a67ab`. This checkpoint concerns only the authored, default-off
`interface.accepted_handshake_opt_in=true` generated VHDL AXI Dual route. It
does not change the omitted/false legacy output. The source-only Dual audit is
`docs/p4a-simple-vhdl-dual-public-selection-audit-2026-12-13.md`.

## Selection and bindings

`main.py` accepts true only on a complete generated AXI Single or Dual
interface with the inferred HDL type, and rejects override, overlay and typed
routes before staging. Selected VHDL Dual also requires exactly one regular,
non-symlink copy of the pinned bundled `internal/axi4_to_wishbone.vhd` in the
authored selected source list. `core/make_wrapper.py` places both adapter
signal declarations before the VHDL architecture `begin`, selects
`ACCEPTED_HANDSHAKE_OPT_IN => true` on each instance, and checks the exact
CORE and DATA Wishbone port names in the selected snippets. The Processor
binding checks ten feedback input ports per role, eleven forward output ports
per role, and the clock/reset input ports. Wrong role, alias, width, direction,
missing source and changed selected snippet fail closed in the focused pure
checks. `tests/test_p4a_simple_vhdl_public_accepted.py` has its directly
superseded Dual rejection assertion changed to a selected Dual assertion.

## Bounded execution

The new fixed generated-wrapper fixture contains an independent CORE sink and
DATA sink. Each delays ACK for three falling-edge request samples and checks
stable address, write enable, data and byte select before ACK. The Processor
drives a read followed by a delayed-write transaction on each role, holds
read and write responses, and checks exact AW, W, B, AR and R handshake counts.
The one GHDL analysis, elaboration and run passed without a prior HDL attempt.
The pass marker at 390 ns was `PUBLIC_VHDL_DUAL_AXI_ACCEPTED_PASS core=2/2
data=2/2`; each role reported one AW, W, B, AR and R handshake, and each sink
reported two requests and two ACKs. Peak process RSS was 7,812, 8,984 and
12,804 KiB for analysis, elaboration and run, respectively. Total recorded
scratch was 32,465 bytes. The exact argv, output, source hashes, generated
wrapper/core/bench hashes and timings are in
`docs/p4a-simple-vhdl-dual-public-accepted-receipt-2026-12-13.json`.

Focused pure selection and directly implicated Single/SV checks passed 7
cases with three HDL cases deselected. Python syntax and `git diff --check`
passed. This proves one selected generated Dual write/read fixture with two
independent delayed Wishbone sinks. Burst behavior, error paths, all reset
states, arbitrary arbitration and complete AXI4 protocol support remain open;
the frozen gate denominator and F03x disposition are unchanged.

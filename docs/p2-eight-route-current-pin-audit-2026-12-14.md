# Eight-route P2 certificate freshness audit — 2026-12-14

Source-only audit at Wrapper `e06f9c7`. The approved denominator is still exactly PicoRV32 SV Wishbone Single, VexRiscv SV Wishbone Dual SIMULATION, and SV/VHDL Single for AHB-Lite, AXI4-Lite and simple one-beat AXI4. This audit did not launch HDL or qualify another route. It checked current file SHA-256 against each production staged validator's source, bench, adapter/endpoint and candidate pins. For candidates, the check is a comparison between the validator's expected SHA and the **actual promoted digest recorded by the cited public repeat**; this source-only audit did not regenerate candidates.

| Exact route | Live pinned inputs and promoted candidate | Latest qualifying public P2-C evidence | Earlier receipt disposition |
| --- | --- | --- | --- |
| PicoRV32 SV direct Single | External selected source SHA `08360509…eb0622` matches the direct observation/binding pin. No adapter or independent staged bench belongs to this direct route. Promoted candidate `ca6e1c13…86942b7` matches the [two-job report](p2c-pico-staged-repeat-2026-12-14.json). | [Two public staged jobs](p2c-pico-staged-repeat-2026-12-14.md) at the unchanged source/config/plan and candidate, with failure preservation. Verdict is signature smoke; a separate bounded generated-wrapper delayed response does not replace it. | Current pin and accepted prior repeat; no new Pico HDL run at `e06f9c7`. |
| VexRiscv SV direct Dual SIMULATION | External source `465818cb…1167b8f`, current endpoint `345f98d3…68d11d5f5`, fixed bench `39339a89…78af0abe2` match the admission/staged pins. Promoted candidate `af1499bc…8547a22` matches the current repeat. | [Split-image two-promotion requalification](p4b-vex-selected-split-image-requalification-2026-12-14.md) observes same byte address in distinct instruction/data images, response/final-state markers, candidate equality and negative controls. | The [older Vex public promotion](p2c-vex-validated-public-promotion-2026-12-14.md) ran the prior fixed program and endpoint bytes; it is historical for that program. |
| AHB-Lite SV Single | Fixture source `6fee3f15…09f42f9`, bench `8a520176…e0467e`, adapter `a4a642e3…02c2561` match current staged pins; promoted candidate `97659c10…55c4e1cb` matches the repeat. | [One-store readback requalification](p4a-ahb-selected-one-store-public-requalification-2026-12-14.md) ran two real public promotions, exact selected observation/binding, and source-drift preservation. | The [earlier read-only repeat](p2c-ahb-single-public-promotion-2026-12-14.md) has older source/bench pins. |
| AHB-Lite VHDL Single | Fixture source `51001520…4a4d926`, bench `2bdabad2…984b18`, adapter `7b29b14b…080ba` match current staged pins; promoted candidate `7463735b…351f449` matches the repeat. | Same two-promotion [current-source requalification](p4a-ahb-selected-one-store-public-requalification-2026-12-14.md), with its own VHDL source, sink and candidate pins. | Same earlier read-only receipt is historical. |
| AXI4-Lite SV Single | Fixture source `206dc46b…b6d531c`, bench `82431224…b010295`, adapter `0299553c…80a07238` match current staged pins; promoted candidate `7b8afa44…0fec7c` matches the repeat. | [Stateful same-address two-promotion requalification](p4b-axi4lite-single-selected-backed-readback-2026-12-14.md), exact selected observation/binding and source-drift preservation. | The [earlier distinct-address repeat](p2c-axi4lite-single-public-promotion-2026-12-14.md) is historical for its source/bench. |
| AXI4-Lite VHDL Single | Fixture source `fd886d65…1b62e`, bench `8bdb7248…ac04cb1`, adapter `e78076a4…2e99c69` match current staged pins; promoted candidate `68490bd1…611d193` matches the corrected VHDL repeat. | Same [current-source requalification](p4b-axi4lite-single-selected-backed-readback-2026-12-14.md); the address-indexed VHDL bench was corrected and its directly affected public two-promotion test reran. | The earlier repeat and the first new VHDL bench hash `cb919053…5d47832` are historical. |
| Simple AXI4 SV Single | Generated source `3dd2ee07…c68b186`, bench `ab54323e…42c5660`, adapter `38a17724…c431255d` match staged pins; promoted candidate `c642710b…e14377ee` matches the repeat. | [Stateful masked same-address two-promotion requalification](p2c-simple-axi4-single-stateful-requalification-2026-12-14.md), with selected observation/binding, accepted responses and read-address drift preservation. Exact capability remains `simple32-id4-onebeat-okay-v1`. | The [earlier distinct-address repeat](p2c-simple-axi4-single-public-promotion-2026-12-14.md) is historical for its source/sink. |
| Simple AXI4 VHDL Single | Generated source `d816c5fc…ef1489`, bench `f7029fd4…e4a41c8`, adapter `00cee624…415ddf08` match staged pins; promoted candidate `21f09a84…dddee83` matches the repeat. | Same [current-source requalification](p2c-simple-axi4-single-stateful-requalification-2026-12-14.md), with its own VHDL source/sink and two promotions. | Same earlier distinct-address receipt is historical. |

The current validators checked here are `core/checked_sv_instance.py` and `core/observed_protocol.py` for Pico, `core/vexriscv_dual_admission.py` and `core/vexriscv_dual_staged_validation.py` for Vex, and the three `core/*_single_staged_validation.py` family modules for AHB, AXI4-Lite and simple AXI4. The current generated-candidate digests stayed unchanged through the four fixture replacements, but that fact alone did not transfer the older P2-C verdicts; the cited real public repeats supplied new verdicts on the new pins. `main.py` and `core/make_wrapper.py` did not change between the later Pico current-candidate run at `1b38e92` and this audit tip. No current source/bench/adapter pin mismatch or missing P2-C repeat was found for these eight exact selections. The older documents above remain valid historical evidence at their recorded bytes. P4-A/B and the bounded P4-C status are separate.

## Dated AXI4-Lite Single alignment-guard addendum — 2026-12-14

The later [selected-only guard correction](p4a-axi4lite-single-alignment-guard-2026-12-14.md)
changes the two AXI4-Lite Single adapter and generated candidate pins,
while retaining their current selected core, bench, profile ID and P2-A
observed port shapes. The SV adapter is now
`f239f2b687ba6e43b3d58a0581521e62a6bef857c34bd8d9ba0ebd6fcc837cca`
and candidate is
`c459118c48047c088f15505f98c86791454350e8844704e0fc43d94207447caf`;
the VHDL adapter is
`ca5e2a21208703d514f8ac23d8475e7b977d6aa03dd6ea9fe4605c9a1db3a3e9`
and candidate is
`c903f84e7825339a064591dbb92e410e229ba1a4885b573955903d11e4eeb908`.
The prior two AXI4-Lite table rows remain the audit's historical `e06f9c7`
snapshot, not current adapter/candidate pins.

On the rebased source atop Wrapper `d7409c5`, the directly implicated
P2-C public repeat passed both language cases. Each case performed two
serial real staged promotions and the selected-source drift rejection,
preserving its first known-good wrapper. The selected generated binding
receipts check the added named Single guard parameter. Focused P4-B
current-pin receipt controls passed for the two AXI4-Lite Single cases.
Neither the original audit nor older source-pinned P2 receipts were
rewritten. No ninth route or broader P4 protocol certificate follows.

## Dated simple AXI4 SV startup addendum — 2026-12-14

The selected simple AXI4 SV bench originally released reset before its first
clock edge. The current bench SHA-256 is
`33067c66b333d684db09a1dd72ef119c8f7e11d1818b7a9a836f3c9a5fa812ff`:
it now requires two reset-low rising edges, no request or ACK during the
second edge, and then releases reset. The directly implicated public P2-C
case passed two real promotions and source-drift preservation in 10.47 s.
Source, adapter and promoted candidate SHA-256 remained unchanged. The
earlier SV bench hash `ab54323e…42c5660` in the table is historical for
these startup bytes; the other seven route types are unchanged.

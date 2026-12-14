# Eight-route P4-B harness backing verdict — 2026-12-14

Starting from Wrapper `e06f9c7`, the selected public AHB-Lite and simple
one-beat AXI4 Single SV/VHDL validators already execute stateful masked
same-address write/readback programs. This source-only change binds their
existing source/candidate/bench pins and exact pass results to the opt-in
`p4b-generation-machine-profile/v1` receipt. No route type, adapter RTL,
candidate bytes, frozen clause or default generation path changes.

| Selected language | Source SHA-256 | Candidate SHA-256 | Bench SHA-256 | Required runtime result |
| --- | --- | --- | --- | --- |
| AHB SV | `6fee3f159d8618f7dc0e1b8941ea5a7229a31c8f448f44ff5db18d33009f42f9` | `97659c1090ea307a65ad613055aaf573b1a7a409f2a49ed9e47902a955c4e1cb` | `8a520176d7af11b461756b43dc571e27e440a70ab8b2fa997b4c708c41e0467e` | `AHB_PUBLIC_SV_SINGLE_PASS write_samples=3 read_samples=2 ack=2 store=1122aa44 completed=1` |
| AHB VHDL | `51001520c3e394aeba2eb407f0ee8dd64c3a50ef139840aa30109462aea4d926` | `7463735b0d01269fe1ad9bc1a969002e94f902d2d70f87b31db50f882351f449` | `2bdabad262e0c8e9d981c15ffa4b9dd2bd260eaea0f726851066ac7ae5984b18` | `AHB_PUBLIC_VHDL_SINGLE_PASS write_samples=3 read_samples=2 ack=2 store=1122aa44 completed=1` |
| Simple AXI4 SV | `3dd2ee076b57851b3a9d953cad086d22f5fbc275879f8b01c02eeb62dc68b186` | `c642710b30227bfeb691f542cd7cc04e8b7aa10d8434015f9c8d6e78e14377ee` | `ab54323eb9c4124758dad4360f5a15b8ae26278ad05032487cdb51cd242c5660` | `PUBLIC_SIMPLE_AXI_ACCEPTED_PASS memory=a1b233d4 read=a1b233d4 bid=5 rid=3` |
| Simple AXI4 VHDL | `d816c5fcb218bc59791401bcf4b2ac9c2b259993848635ebb301fb7a35ef1489` | `21f09a84a2e07b0390486bcfd4b13b4e258f9f9f9457bba59e1a0abeddddee83` | `f7029fd4226251995219e52c7a5d5c1991c27ef14b303193de2ed54c6e4a41c8` | `PUBLIC_VHDL_SIMPLE_AXI_ACCEPTED_PASS requests=2 acks=2 memory=12345644 read=12345644 bid=5 rid=3` |

The [AHB staged validator](../core/ahb_single_staged_validation.py) pins
the source, candidate, bench and adapter before and after a real run, then
returns its exact marker only after checked memory state and completed
traffic. Its bench stores one 32-bit word at Wishbone byte address `0x1040`;
the selected CPU requests AHB byte address `0x1041`, the adapter selects
lane 1, and the backing changes `0x11223344` to `0x1122AA44` on a rising
clock edge. This proves a **single selected harness word**, not a general
AHB address space. The [simple AXI4 validator](../core/simple_axi4_single_staged_validation.py)
pins source, candidate, bench, adapter and tool bytes and now also requires
the extracted pass substring to equal its exact backing result. Its
four-byte harness store at byte base `0x1040` applies the selected SV mask
`D` or VHDL mask `E` on a falling edge and feeds the same-address read.
Both receipts keep `cpu_physical_backing='unknown'` and
`system_endianness='unknown'`.

The public P4-B profile admission checks the new AHB/simple marker **before
candidate promotion**. A missing or changed marker rejects. A focused pure
public simple AXI4 control confirmed that either verdict leaves known-good
wrapper bytes intact. The existing [AXI4-Lite backing receipt](p4b-axi4lite-single-selected-backed-readback-2026-12-14.md),
[current Pico masked run](p4b-eight-route-runtime-topology-decision-2026-12-14.md),
and [Vex split-image public requalification](p4b-vex-selected-split-image-requalification-2026-12-14.md)
provide the other four route boundaries. The Vex `dual_separate` receipt is
about two distinct **validation harness** images at one byte address, not
two CPU-internal RAMs.

## Authored assumption guard

A pure public simple AXI4 call reproduced a concrete fail-open condition
before this change: adding `interface.memory_backing='dual_separate'` and
`interface.endianness='big'` still produced a P4-B receipt with harness
`single_shared` and system endianness `unknown`. Those authored claims were
ignored by the selected P2 preflight. An explicit P4-B Single request now
requires exactly the four top-level keys `files`, `top_module`, `interface`,
`connections` and the four named selected-interface keys for its family.
Any extra authored key, including backing, endian or byte-order assumptions,
rejects before staging. The omitted P4-B route retains its previous
compatibility behavior. Pico's typed route already requires an exact config
shape, and Vex requires its exact config SHA-256.

## Frozen clause verdict for the owner's eight selected routes

| P4-B clause | Bounded verdict at this revision |
| --- | --- |
| (1) External roles and verified backing select memory behavior | **Supported at the validation-harness boundary for the exact eight profiles.** Pico has one selected shared harness and a separate current-candidate masked transaction; Vex has two distinct same-address harness images with independent instruction/data traffic; all six named Single adapters now have a selected stateful shared store and readback. No receipt claims CPU physical storage. |
| (2) Supported address, width, mask and reset/clock settings preserve transactions | **Open.** Current selected transactions establish 32-bit identity width, specific byte-address and mask cases, and the clock edge of each checked backing. Vex's harness base remains unknown. System endianness, memory reset, clock enable and general startup remain unknown; the selected benches do not establish reset cancellation and all supported schedule combinations. Synthetic 64-bit sliding-window work does not make a 64-bit public CPU route. |
| (3) Unsupported conversions/topology assumptions explicit | **Bounded for explicit eight-profile opt-in requests; final gate review remains open.** Wrong profile IDs and 64-bit requests reject, source/candidate pins reject changed width or topology, Vex requires its split-image marker, Pico requires its single-shared harness receipt, and the six named Single receipts require their exact backing verdicts. The new preflight rejects ignored authored machine keys. No concrete unsupported conversion or topology request is known to succeed on an explicit selected P4-B path after this guard. Omitted/default compatibility commands remain callable without a P4-B certificate. |

This is not a P4-B gate closure. The frozen ledger still requires a supported
concrete reset/clock and address/endian policy for clause (2), or an explicit
owner decision that unknown parameters are unsupported for these finite
jobs. `python3 -m pytest -q tests/test_p4b_pico_generation_profile.py`
passed 13 focused pure cases, including all six Single receipts, four
AHB/simple missing/wrong-marker admissions, the public known-good control,
and the authored assumption/default control. Python syntax and
`git diff --check` passed. No new HDL run was needed: this change consumes
the source-pinned public staged verdicts accepted in the earlier AHB and
simple AXI4 route requalifications.

The later [selected Single clause-2 audit](p4b-six-single-clause2-machine-settings-2026-12-14.md)
adds source-pinned no-clear harness reset and direct wrapper-clock/no-enable
facts for those six routes, and narrows the remaining clause-2 blockers.
The table above records the earlier receipt state.

The owner subsequently chose to keep P4-B Open until unknown machine
settings are source-backed and exercised. The selected simple AXI4 SV
[startup refresh](p2-eight-route-current-pin-audit-2026-12-14.md) supersedes
the SV bench hash in that historical table with
`33067c66b333d684db09a1dd72ef119c8f7e11d1818b7a9a836f3c9a5fa812ff`.
Its public two-promotion repeat passed after two reset-low rising edges and
no request or ACK during reset. Source, adapter and candidate pins stayed
unchanged; the other seven route types retain their recorded bytes.

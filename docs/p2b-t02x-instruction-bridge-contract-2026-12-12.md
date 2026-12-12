# T02x selected instruction bridge: bounded correction design

This is a source-grounded design for a future **true-only** extension of the pinned `t02x_readonly_instruction_opt_in` route. It does not change that route, the frozen old config, or other cores. The [delayed-fetch comparison](p2b-t02x-delayed-fetch-alignment-2026-12-12.md) is the negative control: the selected wrapper currently connects `instr_req_o` to Wishbone CYC/STB and also to `instr_gnt_i`, while `instr_rvalid_i` comes from the Wishbone ACK pipeline. The same store word reaches IE with PC `0x10` in the accepted immediate trace and PC `0xa0` in the delayed trace. The delayed data-write response completes; the expected later load is absent.

## Source contract and association

The pinned original `RTL-Processing_Pipeline.vhd` (`16ed7730874a1e7d7da9ec445fd83e382e7ff39eb146053f5b0b14456271b133`) records `pc_ID <= pc_IF` and `harc_ID_wire <= harc_IF` on each rising edge with `instr_gnt_i='1'`. The pinned `RTL-Program_Counter_unit.vhd` (`d4920b230b2b94cd4bbed6ee0bd49b3fda119258abfde5ef63340aef7f8c1d4b`) advances `harc_IF_internal` on the same grant. The pinned patch (`f10e179c5fcb6610027e3abe352b3a58a85b8ef8e9061c2d1bdee5286242c4ad`) registers `instr_word_ID_lat` when `instr_rvalid_i='1'` and `pc_ID_lat`/`harc_ID_lat` when `instr_rvalid_ID='1'`. Therefore one request needs exactly one grant edge, then a **later** response edge carrying the matching word. A same-edge grant and response would make the patched clocked response logic read the previous `pc_ID` and `harc_ID_wire`. The bridge need not discover or export HART: one outstanding grant keeps the core's internally captured PC/HART tuple associated with the returned word.

The grant-aware negative trace shows `instr_req_o` high on consecutive rising edges, including edges before the first response. Waiting for that signal to go low to detect a new request is therefore not a valid completion rule. Conversely, mapping grant to raw ACK can allow repeated Wishbone acceptance while CYC/STB stays asserted. A bridge must own the bus request, grant pulse, and response pulse separately.

## Candidate one-outstanding edge protocol

The selected true-only wrapper would use its own resettable state, captured 32-bit instruction address, captured 32-bit return word, and one-bit response flag. It would replace only the selected instruction-side connections. Its data side and all unselected wrapper bytes remain separate. The edge rules below are a proposed contract, not yet executable evidence:

| State before edge | Required pre-edge condition | Edge action | Next state |
| --- | --- | --- | --- |
| IDLE | Core `instr_req_o=1`, reset inactive | Present `instr_gnt_i=1` before this edge so the core samples one grant; capture that edge's `instr_addr_o`, then issue one Wishbone read with CYC/STB, WE=0, SEL=1111 and held address. | WAIT_ACK |
| IDLE | No request | Keep grant/response and WB request low. | IDLE |
| WAIT_ACK | No qualified WB ACK | Hold CYC/STB and captured address; grant and response remain low even if core request stays high. | WAIT_ACK |
| WAIT_ACK | Qualified WB ACK for the held read | Capture WB data once, lower WB request after this edge; do not grant again. The response must not be sampled by the core on this same edge. | RESPONSE |
| RESPONSE | Captured response present | Present `instr_rvalid_i=1` and captured data before this edge so the core samples one response, with no Wishbone request or grant. | IDLE |
| Any | Reset asserted | Deassert grant, response and WB request; discard captured address/data and pending ACK. A late external ACK cannot become a core response. | IDLE |

The captured address and returned word are paired by this one-outstanding ordering. The core receives exactly one grant for the address, so its source-owned PC/HART registers cannot be overwritten by a second grant before the matching response edge. `instr_req_o` may still be high at the RESPONSE edge; the next IDLE edge may accept a **new** address only after the prior response edge. The bridge must sample the then-current `instr_addr_o`, not reuse the prior captured address. This is a candidate clock contract; whether the core presents the next address by that IDLE edge requires real fixture evidence.

For a classic held-request Wishbone sink, the qualified ACK is only one observed while this bridge has an outstanding CYC/STB read. A high ACK in IDLE or after reset is ignored. If ACK is combinational in the request cycle, the bridge must still provide the core's grant and response on distinct rising edges; the fixture must test this case too. The wrapper's existing `PIPELINED_WISHBONE` ACK mux must not add an undocumented second response or pair the response data with a different edge. A selected bridge implementation should bypass or explicitly account for that mux, with exactly one core-valid pulse per accepted bus ACK.

## Required bounded admission before a production edit

Use a new fixture with the exact selected config, seven source hashes, patch hash, generated wrapper hash, and private GHDL root. Preserve the existing immediate and delayed fixtures as historical controls. One bounded **positive** run must use an independent held-request sink that accepts one read, waits at least two edges, returns the word for the captured address, and then accepts the next request. Check pre-edge grant count, captured address, held WB address/CYC/STB, ACK count, core valid/data, core `pc_ID`/`harc_ID_wire`, IE word/PC association, and the downstream store/load/final store. A **negative** reset/cancellation case must reset with a request outstanding, inject a late ACK, and prove no stale core response or duplicate request; a held-high core request case must prove one grant per completed fetch without deadlock. Run the old selected wiring against the same sink to retain the word/PC divergence control.

Do not implement the bridge or change the public opt-in selection until those transition checks pass. In particular, a correct signature or first store alone cannot establish PC/HART association, duplicate suppression, or reset behavior. If the core cannot present a stable next request under the one-outstanding schedule, the limit is at the core interface and cannot be repaired by a wrapper-only ACK remap.

# P1-B: test-only Ibex grant/response phase correction

The accepted overlay's `PIPELINED_WISHBONE` branch registers the raw CORE and
DATA sink ACK and then drives **both** native `*_gnt_i` and `*_rvalid_i` from
that delayed bit. Ibex's load/store FSM keeps `data_req_o` high until grant.
With the immediate private `Memory` responder, the sink therefore accepts the
same DATA read at cycles 24 and 26, then the signature write at cycles 30 and
32. The prior [negative checkpoint](p1b-ibex-real-dual-image-boundary-2026-12-13.md)
records those exact edges. The CORE request also remains active across
repeated ACK edges. This is a bridge timing defect for the selected profile;
an immediate sink ACK on each active edge is not an unsolicited response.

The diagnostic made a **test-only copy** of the SHA-pinned overlay. It changed
only two connections: native instruction grant receives raw `core_ack`, and
native data grant receives raw `data_mem_ack`. The existing registered ACK and
data still drive native response-valid and response data one cycle later.
In the non-pipelined branch `_core_ack=core_ack` and
`_data_mem_ack=data_mem_ack`, so this proposed two-line correction would leave
that branch's grant level equal to its current value. It does not establish
same-cycle native response legality or other back-to-back behavior there.
The original RV-Bench overlay checkout was not edited.

The one 65-source Verilator build and short run passed in 8.56 seconds, with
build/runtime subprocesses taking 8.469/0.005 seconds. The generic validator
still classified only signature smoke. Independent two-port monitoring passed
490 sampled edges and 244 completed responses. The DATA edge/accepted-event
reconciliation passed **2/2**: one DATA read from byte address 0 returned 5
at cycle 24, and one DATA write to `0x3c` carried 5 with select `0xf` at cycle
28. The CORE fetch at address 0 returned the different instruction word
`0x00002103`. There were no additional DATA completions or writes. The
source-only replay of the saved raw stdout checked the final oracle; the live
pytest passed once without a retry. The candidate wrapper SHA-256 is
`7b2949d92a9ac19205d7c7cdadfd95b787eca1ed9796a3c0d447378661194627`;
the full input, argv, output hashes and 5,079,137-byte scratch receipt are
[saved here](p1b-ibex-split-phase-candidate-2026-12-13.json).

For a production correction, change only those two grant associations in
`RV-Bench/overlay/ibex/wrappers/ibex.sv`, then update Wrapper's exact Ibex
overlay allowlist hash in `main.py` and current selected-job source pins.
Preserve historical negative receipts under their original digest. Re-run one
public selected Ibex job using the corrected overlay and a real two-image
response plan; test the non-pipelined branch separately if it remains declared
supported. The separate raw-text `dual_separate` role guard rejects this
overlay's legal conditional final port and needs a source-grounded parser
correction before claiming explicit backing admission. Neither correction was
made in this test-only checkpoint. P1-B remains Open, and the frozen checklist
and criterion IDs are unchanged.

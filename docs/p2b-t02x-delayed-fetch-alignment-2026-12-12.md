# T02x delayed fetch alignment — 2026-12-12

Foundation `1ce9625`. The accepted immediate T02x VCD is pinned as `tests/fixtures/t02x_immediate_accepted.vcd` (39,919 bytes, SHA-256 `4f7f3ce5ea335a853079f0f2560d6597a4a61aa01f1609dc152978b6943e6cc0`). A single authorized rerun of the **unchanged** grant-aware queue fixture retained `tests/fixtures/t02x_grant_queue_diagnostic.vcd` (81,379 bytes, SHA-256 `114a33a785d942c924257b434b14293f8e830a270379dfe70ed5fc24bef1390d`). Its [exact JSON receipt](p2b-t02x-grant-queue-diagnostic-2026-12-12.json) records the three GHDL argv lists, zero return codes, source/job hashes, and event summary. Preflight measured MemAvailable 23,736,092 KiB and `/tmp` free 15,488,876 KiB; outer peak RSS was 48,464 KiB and wall time 0.50 s. The independent oracle again first failed at `data read from address 0x3c was not granted` within 80 cycles. This rerun changed only test evidence retention; production code and the test memory/response oracle remained unchanged.

The pure comparison selects unique source-bound declarations at the GHDL 1 fs timescale. `PC_IE` below is `u_processor.pipe.pc_ie_wire`, and `IE word` is `u_processor.pipe.instr_word_ie_wire`, both sampled after the rising-edge VCD changes. Bus request/ACK values are sampled before the edge.

| Edge | Immediate accepted run | Grant-aware delayed run |
| --- | --- | --- |
| 25 ns | Instruction request at address 0; external ACK already high. | Same first request; no external response yet. This latency difference is intended. |
| 55 ns | Core has already reached PC 4 after the immediate first word. | First queued `0x00500593` response and core `instr_rvalid_i=1`. |
| 145 ns | Store word `0x02b02e23` reaches IE with **PC_IE=0x10** and `busy_ie=1`. | IE has not yet reached the store word. |
| 155 ns | Data store `0x3c`/5 receives external ACK; the saved immediate trace stops. | Store word is in the delayed fetch stream. |
| 175 ns | No saved post-store observation. | The same store word reaches IE with **PC_IE=0xa0** and `busy_ie=1`. This is the first attributable word/PC association disagreement. |
| 185 ns | — | Store request is `cyc=1`, `we=1`, address `0x3c`, data 5; no ACK yet. |
| 195 ns | — | Test sink raises its queued write-response ACK after the edge. |
| 205 ns | — | External data ACK is high before the edge; core `data_rvalid_i=1` and `busy_ie=0` after it. The write wait did complete. |
| 215–805 ns | — | Instruction requests resume, but no granted data read of `0x3c` appears. |

The pinned original pipeline (`16ed7730874a1e7d7da9ec445fd83e382e7ff39eb146053f5b0b14456271b133`) updates `pc_ID` on `instr_gnt_i`. The pinned patch (`f10e179c5fcb6610027e3abe352b3a58a85b8ef8e9061c2d1bdee5286242c4ad`) registers the instruction word when `instr_rvalid_i` arrives and `pc_ID_lat` under `instr_rvalid_ID`. The selected wrapper maps `instr_gnt_i` to `core_cyc` and `instr_rvalid_i` to the registered `core_ack_mux`. Thus a grant can advance the core's PC/thread association before its response word arrives. The immediate trace aligns the store with PC `0x10`; the delayed trace associates that same word with PC `0xa0`. The later missing load follows this mismatch, while the data write response itself reached the core and cleared its busy state.

This proves the **selected integration does not preserve instruction word/PC association under this queued delayed response**. The two traces have different response timing and the immediate trace ends at the first store, so they do not prove the first incorrect grant edge or every later causal step. The queue fixture accepts a request each asserted rising edge, whereas a classic Wishbone sink expects held CYC/STB until ACK. A production correction must first define that exact request/grant/response contract and bound the number of outstanding fetches. Changing `instr_gnt_i` blindly to ACK could repeat external requests while CYC remains asserted. No production edit, ISA claim, general protocol claim, or P2-B closure is made here.

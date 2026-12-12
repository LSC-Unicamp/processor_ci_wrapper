# P2-B T02x selected generated wrapper checked map — 2026-12-12

Status: **40-port structural candidate passed; semantic compatibility unresolved.** This is a pure, read-only checkpoint from Wrapper tip `97c6167a5c6dd4c028a54ebde43003f3689f2bfc`. It does not establish a correct generated map, protocol timing, CFG-02 equality, M2 closure, or production activation.

## Identity and scope

- The accepted [P2-A original-top observation](p2a-t02x-ghdl-ports-2026-12-12.json) reports `matched`, `pin_status: verified`, 40 ordered ports, and matched original-top generic defaults with the original generic selection **omitted**. The local RV-Bench and T02x source revisions were checked against `bc479527debe00bee704f16a86b2ae739114adad` and `9eee6d732b2fd023d5fc3b99d77a9c500b0d2750`.
- All ten observed fixed-input/source file SHA-256 values matched: config `b173d5524e956838690ca75a16f5186d634a98f98bfb09b896db4f1b97478c1d`, patch `f10e179c5fcb6610027e3abe352b3a58a85b8ef8e9061c2d1bdee5286242c4ad`, overlay `446e8e314b4da429c91f0427bcfa731da52448e19c8209dbe4a3b34fe5e9fa0f`, and the seven ordered source hashes in the P2-A observation. The saved actual and later main jobs agree on config and source revision, and the later job's ordered selected files equal the P2-A seven sources.
- The selected wrapper is **generated**, not the pinned overlay. The [earlier actual-job capture](cfg02-wrapper-t02x-actual-job.json) has a byte-verified `current.wrapper_text`. Replacing its sole `fetch_enable_i => 1'b1` occurrence with `fetch_enable_i => '1'`, exactly as recorded by the [later main job](cfg02-wrapper-klessydra-main-actual-jobs.json), yields SHA-256 `02fe1ad924922fcbe4de34249ab7febc99472bead10b0859159a42b707bf519b`, equal to the later selected rendered-wrapper hash. That reconstructed text is the association input checked here.

## Checked association result

[The focused pure test](../tests/test_p2b_t02x_checked_map.py) contains an explicit, ordered 40-row manifest: original-top name, input/output direction, resolved width, reviewed role, binding kind, and selected generated expression. Its name/direction/width columns match all 40 semantic P2-A observations in order. `core.checked_vhdl_binding.checked_port_map` accepts the complete manifest. The existing `main._check_typed_overlay_port_map` parses the reconstructed selected generated wrapper and finds exactly the candidate's 40 named expressions. This is a **structural positive** under the checkers' current contracts; expression behavior and latency are outside them.

The reviewed role groups remain distinct: instruction request/address/read data/response valid use `core_cyc`, `core_addr`, `core_data_in_mux`, and `core_ack_mux`; data equivalents use `data_mem_cyc`, `data_mem_addr`, `data_mem_data_in_mux`, and `data_mem_ack_mux`. `instr_gnt_i => (core_cyc)` and `data_gnt_i => (data_mem_cyc)` are separate required associations. The generated text maps `clk_i => clk_core`, `rst_ni => not rst_core`, `clock_en_i => clk_core`, and `fetch_enable_i => '1'`. The test also covers every remaining control, interrupt, debug, open output, and external performance counter association.

Two pure negative mutations fail with actionable port diagnostics: exchanging instruction/data response-valid muxes reports `association mismatch: instr_rvalid_i` in the direct map checker (and a response-role mismatch when passed as a wrongly annotated binding); omitting `instr_gnt_i` reports `missing required binding: instr_gnt_i` in `checked_port_map`.

## Unresolved semantics and explicit-null states

The pinned raw config authors `clock_en_i: "1'b1"`, whereas the selected generated wrapper binds `clock_en_i => clk_core`; the unselected overlay uses `'1'`. The later main job changed only `fetch_enable_i` to `'1'` in its disposable input. Structural acceptance does **not** reconcile the authored clock-enable constant with the generated clock signal. Whether the generated clock-enable behavior is intended is **unknown/incompatible with the authored value**, and the map is not qualified as semantically correct.

The raw `connections` object contains **present explicit JSON null** entries for `core_we`, `core_sel`, and `core_data_out`. The selected generated wrapper declares those instruction-side outputs but has no assignment to them. This state is distinct from the omitted raw `generic_map`, `work_library`, `source_files`, and `parameters` fields, and from the unselected overlay's `core_we <= '0'` and `core_sel <= (others => '1')` defaults. The nulls provide no typed drive or implicit overlay fill. Physical memory topology, classic Wishbone timing, and the cause of the saved timeout remain unproven, consistent with the [topology observation](t02x-topology-observation-2026-12-10.md).

## Verification

`python -m unittest discover -s tests -p 'test_p2b_t02x_checked_map.py' -v`: 5 passed. `python -m py_compile tests/test_p2b_t02x_checked_map.py` and `git diff --check` passed. No GHDL or Verilator runtime was invoked.

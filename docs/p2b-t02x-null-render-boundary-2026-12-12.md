# P2-B T02x null render boundary — 2026-12-12

Status: **source-only, report-only resolution; P2-B semantics remain open.** Reviewed from clean Wrapper foundation `8e4fec398302469653b15e961caba62d578ffedc`. No HDL tool, simulator, or tests were run. This continues the accepted [clock-enable and null report](p2b-t02x-clock-enable-null-semantics-2026-12-12.md) (`d3d2c48`) and [null-output consumer report](p2b-t02x-null-output-consumers-2026-12-12.md) (`02da317`).

## Pinned evidence

The raw [T02x config](/home/gabcro/Code/Processor_CI/RV-Bench/config/cores/T02x.json) hashes to SHA-256 `b173d5524e956838690ca75a16f5186d634a98f98bfb09b896db4f1b97478c1d`. It authors present JSON null for `core_we`, `core_sel`, and `core_data_out`, and `"1'b1"` for `clock_en_i`. The [original core](/home/gabcro/Code/Processor_CI/RV-Bench/cores/T02x/klessydra-t0-2th/STR-Klessydra_top.vhd) hashes to `db9d10b8f1a12f98bc56684f76ae0f7c7c1ff6ac5d4e7c40ba9697ea28f11263`. Its instruction interface has no write, byte-select, or write-data output. `clock_en_i` occurs only in its entity declaration in the pinned core source tree; pipeline and program-counter state use `clk_i`.

The selected generated receipt is `current.wrapper_text` in [the captured job](cfg02-wrapper-t02x-actual-job.json), with the sole `fetch_enable_i => 1'b1` replaced by `fetch_enable_i => '1'` as in [the later main job](cfg02-wrapper-klessydra-main-actual-jobs.json). This reconstructs SHA-256 `02fe1ad924922fcbe4de34249ab7febc99472bead10b0859159a42b707bf519b`. The selected text maps `clock_en_i => clk_core`, declares all three null outputs, and has no assignment for them. The unselected overlay does not supply generated-wrapper values.

The selected [verification top](../internal/verification_top.vhd) and [memory](../internal/memory.vhd) hash to `08b9ce18ae6b655025c697bc263d382780922b09eedf0f19726d4e0f2fec52dc` and `a476936d633c9620468a414ad440c6e051dfb06aa87578e05e0bc150d60e783d` respectively.

## Renderer boundary and consumer effect

In [`generate_instance_vhdl`](../core/make_wrapper.py), wrapper mapping entries are interpreted as wrapper signal to processor port. Present null entries fail both the declared-port association and non-null expression branches (lines 820–846). No VHDL output fallback consumes `CONTROLLER_SIGNALS_NON_OPEN`, and the mapping loop only builds assignments for a non-null expression or an alias. The three null outputs consequently remain undriven. This preserves the authored nulls; it does not mean the output ports have defined external values.

For `clock_en_i`, the port-map loop checks `clk`/`clock` in an input port name before its explicit `port in mapping` branch (lines 906–967). It therefore selects `clk_core` for `clock_en_i` even though the raw mapping authors a constant. Simply moving the mapping branch ahead of the clock heuristic would emit Verilog-form `1'b1` into VHDL; a correction would also need a typed literal. The pinned core has no source consumer of this input, so the mismatch is source-faithfulness evidence, not a demonstrated cause of the saved timeout.

The selected dual-memory harness binds `core_we` and `core_data_out` to first-memory `we_i` and `data_i` (verification top lines 78–85, 103–119); `core_sel` is omitted from that harness's port maps. Memory read data requires `we_i='0'` (memory lines 93–99), while ACK ignores `we_i` (line 104) and the write branch uses `data_i` only with `we_i='1'` (lines 107–121). Thus `core_we <= '0'` is a source-supported candidate for this read-only instruction path. Neither this consumer nor the original core fixes a required value for `core_sel` or `core_data_out` at the public wrapper boundary. The selected dual branch exports data-memory signals, but still connects the first memory to `core_we`.

## Decision

No renderer change is justified by this source record alone. A T02x-specific implicit fill of present nulls would silently change authored mapping; a general fill would affect other cores. A clock-only change would leave the selected instruction-memory read gate unresolved. The finite next decision is to approve an explicit T02x instruction-output contract: specify `core_we='0'`, and specify typed values **or an accepted unused-output rule** for `core_sel` and `core_data_out`, including the public wrapper-pin contract. With that contract, an opt-in renderer mode can be reviewed to apply only those explicit choices and render `clock_en_i`'s authored constant as VHDL `'1'`, with focused pure checks that default behavior and present nulls remain intact. Structural 40-port acceptance stays intact; semantic compatibility, timing, timeout cause, and full P2-B closure remain unproven.

Validation: read-only source and SHA-256 checks for the four pinned files and reconstructed selected wrapper, followed by report diff review and `git diff --check`; zero tests.

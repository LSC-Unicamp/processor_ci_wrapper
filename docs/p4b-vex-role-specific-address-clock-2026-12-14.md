# Vex selected external address regions and sink clock edge

The exact selected Vex Dual validation job has two external roles and no
single common memory base. Its pinned
`vexriscv_dual_store_load_tb.sv` requires instruction fetches from the
separate instruction image starting at byte address `0x80000000`, checks
distinct data-image responses at that same byte address, and performs
uncached data IO at `0xF0001000`. The selected endpoint source emits
`{saved_adr, 2'b00}` for both roles, so it scales 30-bit word addresses to
32-bit byte addresses **without adding a base offset**. The data and
instruction sinks run in `always @(negedge clk)`; the selected endpoint
state updates at the rising edge. The independently checked split-image
public result binds these source bytes to the unchanged generated candidate.

The opt-in Vex P4-B receipt now records
`harness_address_base_bytes='role_specific'`,
`endpoint_address_base='no_base_offset'`, and
`memory_clock_edge='falling'` for the selected external harness. The
separate selected byte-store/load feature establishes only lane 1, recorded
as `harness_write_mask='selected_byte_lane_1'`. The exact
role-specific addresses above remain in this source-pinned evidence; the
scalar base field cannot represent a dual-role image plus uncached region
as one number. No configurable base, other address range or CPU-internal
storage is inferred. This is a source-backed receipt clarification, with no
candidate, bench, source, adapter or default-generation change. The focused
pure receipt suite passed `13/13`; syntax and diff checks passed. No HDL
rerun was needed for unchanged selected behavior.

# Selected T02x bridge and VHDL dual error review

Reviewed merged Wrapper foundation `3939aaa29b67b4f220065454cab3ce25ce07a267`.
Selected production hashes: `main.py` `7180a9b2`,
`core/make_wrapper.py` `08453d2a`, `core/t02x_held_bridge.py` `e35fb86c`,
`templates/wrapper_vhdl.j2` `178b0f99`, and
`internal/axi4lite_to_wishbone.vhd` `5bc44e0d` (SHA-256 prefixes).

The exact T02x preflight in `main.py` requires the VHDL Custom Dual true
selection, seven ordered source hashes, present-null instruction outputs,
authored clock/fetch literals, and the specific 13 instruction/data role
connections. In `core/make_wrapper.py`, the selected bridge overrides the
13 core port associations, adds only one instruction and one data state
machine, and keeps the instruction WE/SEL/write-data tie-offs separate from
the data channel. The two CYC outputs are driven by their corresponding
state machines; the renderer's existing alias assignments drive STB from
each matching CYC. Held instruction address and held data WE/BE/address/data
each have one selected driver. The registered ACK/data muxes in the VHDL
template do not drive these selected bridge response signals. No duplicate
driver or cross-role assignment was found in the selected route.

`core/make_wrapper.py` binds each true-only VHDL dual adapter error input to
its corresponding wrapper input. The template gives the new inputs zero
defaults, and the omitted/false route keeps the old literal zero bindings.
The accepted error fixture checks independent delayed core/data error ACKs,
SLVERR responses, held VALID, and role counts. The accepted T02x public trace
checks 32 instruction grants, a delayed data load, and the final store;
neither receipt establishes general bus or ISA behavior.

One bounded reset fixture proves that both pending T02x requests are
cancelled and late ACKs **while reset is asserted** do not create responses.
The state machines test only `core_ack`/`data_mem_ack` once in `wait_ack`.
If an external ACK from a cancelled request remains asserted after reset
release and overlaps a newly granted request, the bridge cannot distinguish
it from that new request's ACK. No accepted fixture covers that condition.
This is an environment/transaction-identity boundary, not a demonstrated
failure under the independent held-request sink, which deasserts ACK outside
its active request. A future claim about such stale responses needs an
explicit post-reset ACK contract and a separate adversarial fixture.

The focused pure run passed 45 cases with three HDL/replay cases deselected:
`test_p2b_t02x_readonly_optin.py`,
`test_p2b_t02x_selected_config_migration.py`,
`test_p2b_t02x_public_held_bridge.py`,
`test_p4a_axi4lite_public_vhdl_dual_error.py`, and
`test_p4a_axi4lite_public_vhdl_dual_optin.py`, using
`-k 'not once and not saved_trace_replay'`. No HDL run or production edit was
made in this review. P2-B and P4-A remain Open; ledger and source pins are
unchanged.

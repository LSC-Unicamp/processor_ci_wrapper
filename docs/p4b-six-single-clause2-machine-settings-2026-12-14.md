# P4-B selected Single machine-setting audit — 2026-12-14

Starting from Wrapper `29f988a`, this source-only increment reviews the six
named Single SV/VHDL routes. It does not change their generated candidates,
staged validators, fixtures, adapter RTL, default generation or frozen
checklist. The opt-in [generation profile](../core/p4b_generation_profile.py)
continues to take the current source/candidate/bench/adapter pins from each
family's staged validator; it does not embed a copy of their candidate
hashes. That matters because the parallel P4-A AXI4-Lite guard may change
selected adapter and candidate pins before integration.

| Selected routes | Checked address and mask transaction | Harness state and clock | Reset and enable fact |
| --- | --- | --- | --- |
| AHB-Lite Single SV/VHDL | The selected CPU issues AHB byte address `0x1041`; the adapter presents 32-bit Wishbone byte address `0x1040`, select `2`. The seeded `0x11223344` one-word backing becomes `0x1122AA44`, then supplies the same-address readback. This is a selected byte access at offset 1, not a general alignment range. | One 32-bit harness word at selected base `0x1040`; byte lane 1 updates on the rising edge of the bench clock. | The checked generated wrapper maps active-low `rst_n` to CPU `rst_ni` through `rst_core`. The seeded harness word has no reset-clear assignment. `clk_core` is assigned directly from `sys_clk`; there is no separate clock-enable on this selected wrapper. |
| AXI4-Lite Single SV/VHDL | Both selected programs write/read `0x1040`. The checked SV byte select `1` produces `0x112233D4`; VHDL halfword select `C` produces `0x12343344`. The exact bench guards byte-address range `[0x1000, 0x1400)` and four-byte alignment for these word requests. | One 256-word, 32-bit harness array at byte base `0x1000`; selected mask lanes update on the falling bench edge. | Same active-low CPU reset and direct wrapper clock. The seeded array is not cleared by initial reset. The staged validator's earlier `memory_reset='unknown'` backing subreceipt was conservative; the opt-in generation profile now records the narrower source-pinned **harness** no-clear fact. |
| Simple one-beat AXI4 Single SV/VHDL | Both selected programs write/read `0x1040`; SV select `D` produces `0xA1B233D4`, VHDL select `E` produces `0x12345644`. The four byte cells and exact address check prove this selected aligned word only; they do not establish a general unaligned policy. | One four-byte harness store at byte base `0x1040`; selected byte lanes update on the falling bench edge. | Same active-low CPU reset and direct wrapper clock. The seeded four-byte store has no reset-clear assignment. |

For all six, `memory_reset='none'` means **the pinned validation harness
backing has no reset-clear path**. It does not certify cancellation of a
pending transaction during reset or CPU-internal memory retention.
`clock_enable='direct_sys_clk_no_enable'` means the selected generated wrapper drives its
core/adapter clock directly from `sys_clk`; it does not describe power
management inside the CPU. The [SV template](../templates/wrapper_sv.j2)
assigns `clk_core = sys_clk` and `rst_core = ~rst_n`; the [VHDL template](../templates/wrapper_vhdl.j2)
has equivalent assignments. Pure rendered-candidate inspection confirmed
the selected AHB, AXI4-Lite and simple AXI4 Processor and adapter
clock/reset associations in both languages. The current public staged
stateful runs use these generated candidates and pin the selected source,
bench and adapter bytes. The profile still records CPU physical backing,
system endianness and startup sequence as `unknown`; one byte-lane result
does not determine a system endian policy.

The [Vex Dual plan](../core/vexriscv_dual_direct_plan.py) separately checks
`word30_shift_left_2_byte32` for both external roles. Its pinned endpoint
emits `{saved_adr, 2'b00}`; the opt-in receipt now reports
`endpoint_alignment='word_shift_4_byte_aligned'`. This is an endpoint
address-format fact, not a claim about harness capacity or arbitrary CPU
accesses. Pico's CPU reset remains `unknown` in its receipt in this slice.

## Unsupported-setting boundary and clause-2 verdict

An explicit selected Single P4-B request permits only the four previously
admitted top-level config keys and four named selected-interface keys. The
focused pure public control confirms that `interface.unaligned=true` is
rejected **before staging**, while omitted P4-B behavior stays on its
compatibility path. A separate pure source-only probe found that an extra
`connections.memory_base` key is rejected by the existing simple AXI4
21-port binding count. No new accepted explicit unsupported conversion or
topology setting was found on the selected P4-B path. These checks do not
qualify every alias a legacy caller might use outside the eight opt-in
profiles.

Frozen P4-B clause (2) remains **Open**. The six selected stateful programs
now have source-pinned byte-address, 32-bit identity-width, selected mask,
backing clock-edge, active-low CPU reset, no-clear harness memory and direct
wrapper-clock facts. Pico/Vex still have unknown reset/clock or harness-base
details, system endianness remains unknown across all eight, and none of the
selected runs establishes mid-transaction reset cancellation, a clock-enable
variation or a general startup sequence. The owner must either declare those
unknown settings unsupported for a finite job and make that policy explicit
at admission, or provide matching source-backed transaction evidence. A
receipt with unknown fields alone cannot close the original clause.

`python3 -m pytest -q tests/test_p4b_pico_generation_profile.py` passed
13 focused pure cases. Python syntax and `git diff --check` passed. No HDL
run was needed for these receipt and preflight facts.

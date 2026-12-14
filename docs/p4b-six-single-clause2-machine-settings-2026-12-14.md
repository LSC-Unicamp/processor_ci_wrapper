# P4-B selected Single machine-setting audit — 2026-12-14

Starting from Wrapper `29f988a`, this source-only increment reviews the six
named Single SV/VHDL routes. It does not change their generated candidates,
staged validators, fixtures, adapter RTL, default generation or frozen
checklist. The opt-in [generation profile](../core/p4b_generation_profile.py)
continues to take the current source/candidate/bench/adapter pins from each
family's staged validator; it does not embed a copy of their candidate
hashes. That matters because the parallel P4-A AXI4-Lite guard may change
selected adapter and candidate pins before integration.

The initial unknown-field verdict below is historical at this foundation;
the Pico, Vex and six Single addenda at the end record later source-backed
initial startup evidence. The [frozen-gate audit](p4-frozen-gate-assumption-audit-2026-12-14.md)
clarifies that CPU internal backing, an absent clock-enable variant and
arbitrary startup schedules are not separate closure requirements. P4-B
remains Open for the supported external machine behavior still unproved.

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

**Owner scope decision, 2026-12-14:** keep P4-B Open until the remaining
wrapper-facing machine settings, including system byte order, startup and
reset behavior during traffic, are source-backed and exercised for the
approved eight route types. Do not turn an `unknown` receipt field into an
unsupported-setting policy to close this gate. The earlier question also
named CPU physical backing; that was overbroad. The frozen P4-B clause asks
for the **external ports' verified backing arrangement**, which the selected
harness receipts establish at their exact pins. A core's internal RAM or
cache layout is not a separate closure criterion unless it changes an
observable external role or transaction. The selected harness facts above
do not substitute for the still-missing machine evidence.

**Pico selected startup and byte-order continuation, 2026-12-14:** the exact
Pico public `pico32-single-harness-v1` receipt now pins `soc_main.cpp` SHA-256
`335099464f72ea92b2e11945ae734e45fc5ec2bb0e5fb681dd15643b88cdc03d`.
The generated wrapper maps `clk_core=sys_clk`, `rst_core=~rst_n`, and the
pinned `picorv32_wb` source maps `resetn=~wb_rst_i`. The real selected
masked-memory run passed again with candidate SHA-256
`ca6e1c13c2d981184f3708aaa09d7ccac533aec52c53c8b2621a212da86942b7`.
Its VCD SHA-256 is
`11bb72cb0836471f3da890e46ccf22ddc31b1e736157a29b915faec4dc784871`:
the first five rising edges at 0, 40, 80, 120 and 160 ps have `rst_n=0`
and no `cyc`, `stb` or `ack`; the next rising edge at 200 ps has `rst_n=1`.
The independent memory and bus oracle again checked byte-lane-zero store
and whole-word/read-byte results consistent with little-endian mapping.
The opt-in receipt now records this **selected** initial-reset/startup,
active-high CPU reset, direct clock, no-clear harness memory and little-endian
byte-lane behavior. It does not certify reset during traffic, CPU physical
storage, or the other seven routes' unknown settings. One focused real
Verilator test passed in 11.26 s and 13 focused pure profile tests passed;
syntax and diff checks passed. P4-B stays Open under the owner's decision.

**Vex selected initial-reset continuation, 2026-12-14:** the already pinned
`vexriscv_dual_store_load_tb.sv` initializes separate instruction and data
images, holds `reset=1` across eight clock ticks, checks both sinks and
external requests quiescent after the first two reset edges, and then releases reset
before the same-address split-image load and IO store/load. The public
two-promotion [requalification](p4b-vex-selected-split-image-requalification-2026-12-14.md)
executed that exact bench and source. Its opt-in receipt now records the
exercised initial-reset sequence, direct clock with no enable, and retained
initial images. This is **initial** reset evidence; it does not establish
pending-request cancellation or memory contents after reset during traffic.
The Vex system byte order, physical CPU backing and harness base remain
unknown. No new HDL run was needed for these unchanged, source-pinned bytes.

**Simple AXI4 SV startup correction, 2026-12-14:** the earlier selected SV
bench released `rst_n` before the first clock edge, so it did not exercise
synchronous startup reset. The current pinned bench holds reset through two
rising edges, fails if a request or ACK appears during the second, and then
runs the unchanged masked write/readback program. Its two-promotion public
P2-C repeat and source-drift control passed on the new bench SHA-256
`33067c66b333d684db09a1dd72ef119c8f7e11d1818b7a9a836f3c9a5fa812ff`.
The SV opt-in P4-B receipt first stated that exercised initial startup;
the VHDL receipt remained `unknown` until the six-route review below.
Neither language gains a mid-transaction reset claim. The source, adapter,
candidate and approved route type are unchanged. P4-B remains Open.

**Six Single initial-startup receipts, 2026-12-14:** the unchanged, pinned
AHB SV bench holds reset for two rising edges; AXI4-Lite SV holds it for
three. The three selected VHDL benches release active-low reset at 12 ns,
after the 5 ns rising edge and before the 15 ns rising edge. The corrected
simple AXI4 SV bench holds it for two rising edges. All six benches then
completed their selected stateful transactions in the already accepted P2-C
public runs (with the simple SV repeat refreshed above). Their opt-in
receipts now state these **initial** startup schedules instead of `unknown`.
This uses the exact source and bench pins in their staged validators; it
does not certify quiescence at every initial edge, reset during traffic,
arbitrary startup timing or CPU physical memory. P4-B remains Open.

`python3 -m pytest -q tests/test_p4b_pico_generation_profile.py` passed
13 focused pure cases. Python syntax and `git diff --check` passed. No HDL
run was needed for these receipt and preflight facts.

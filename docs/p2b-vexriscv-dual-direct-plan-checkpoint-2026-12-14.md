# Pinned VexRiscv Dual direct-binding plan

Foundation: accepted Wrapper `5c61118`. The new immutable
`vexriscv-dual-direct-plan/v1` receipt consumes and replays the exact saved
topology admission and the separate protocol classifier. Their current
SHA-256 pins are `6e0b40cb6673f3eb93c92c6c0c8f57b6d26f9e7718fd92ce522fca790e677fea`
and `11a5665041a1e218300b81efd6d8bef5630c96a8e1f337b0cd0116d1513087d8`;
the saved original-top observation is
`7b4ce264ffa7273e4cf5e9b69d9499a289cdb3dc6d6eb8f09e262c7e99599884`.
The admitted source is the single pinned `VexRiscv.v` from the selected
`Wishbone/Dual` config. No top parameter override is present.

The plan gives every one of the 27 original top ports one typed disposition
in tool order. The 11 `iBusWishbone_*` ports map only to conceptual
instruction `core_*` nets; the 11 `dBusWishbone_*` ports map only to
`data_mem_*`. Both 30-bit word `ADR` outputs require an exact two-bit
left shift into 32-bit byte addresses. The plan preserves each side's
CYC/STB/WE, 32-bit read data, four-bit SEL and ACK direction/width; dBus
write data is also preserved.
The one-bit `clk` and active-high `reset` map to `clk_core` and `rst_core`.

The pinned source drives read-only `iBusWishbone_DAT_MOSI` as X. Its
32-bit top-port disposition is therefore `unused_read_only_x`, with no
wrapper endpoint. A separate immutable, typed wrapper default requires
`core_data_out` to be 32-bit constant zero under
`read-only-ibus-write-data-v1`. The dBus write-data port remains an
identity binding to `data_mem_data_out`. There are 21 unique top-bound
targets plus the separate `core_data_out` default; an X-valued instruction
port never drives the wrapper output.

No policy is inferred. Callers must explicitly choose
`interrupts-low-v1` for all three one-bit interrupt inputs,
`error-free-sink-v1` before either one-bit ERR input may be tied low, and
`linear-cti-bte-per-beat-v1` to preserve both three-bit CTI and two-bit
BTE sidebands per endpoint. These are **plan requirements**, not proof that
the current wrapper has sideband ports or that a physical sink cannot
return errors. A later selected endpoint/renderer must implement and check
them or reject the plan before public promotion. The plan records
`physical_storage=unknown`; it does not infer two RAMs from `two_memory=true`.

The sole focused pure test passed for the exact current source/tool/saved
evidence and rejected absent policy, changed role or protocol, missing
endpoint and stale saved source hash. It checked all 27 ordered ports,
address conversions, data/SEL/ACK/ERR/CTI/BTE widths, the unused
instruction write-data port, the independent 32-bit zero default, and
immutable storage:

```text
python -m pytest -q --tb=short tests/test_p2b_vexriscv_dual_direct_plan.py
1 passed
```

Python syntax and staged diff checks passed. No `main.py`, template,
adapter RTL, model or simulator changed or ran. This is a source-only plan,
not a generated binding, accepted transaction or P2-B/P4-A closure claim.
The frozen checklist and ledger were not edited.

# Finite Aquila native P2-A observation decision

Foundation: accepted Wrapper `aa8a014`, clean isolated worktree. This is an
independent decision against the three unchanged frozen P2-A clauses for
the exact pinned Aquila `SIMULATION` original top. It supersedes the first
missing-clause conclusion in
`p2a-aquila-native-frozen-clause-decision-2026-12-14.md` after the separate
classifier integrated. Current SHA-256 values: source association
`fbf5a1e7d1e85c1bc06113881f05a345ceb3ab205abfda29123b480e74ff464e`,
protocol classifier
`8d2172c4365ab0f78acf53635c5dcb43cb3e5256c13e2bfb76fee98b1e3c1bd3`,
native admission
`e8b45fc60d00b75af691e58465377dcda1bdf74fc2779fb42698e320dae800bd`,
and saved JSON checkpoint
`65bd621e09d2e03f591ebb6ee3d8e6e57aa14980ea5bc1ca35f8d3f8662a0c90`.

| Frozen clause | Exact pinned evidence | Decision |
| --- | --- | --- |
| (1) Tool-grounded typed top with clock/reset and resolved parameters | The byte-pinned Verilator JSON-only observation identifies one 21-port `aquila_top` from the patched 27-source selection, one-bit input `clk_i` and `rst_i`, exact directions and widths including three 256-bit data ports, and `HART_ID=0`, `XLEN=32`, `CLSIZE=256`. Public `admit_pinned_aquila_native_top` rechecks the current config, checkout, patch and saved file before admission. | Met for the exact SV `SIMULATION` top only. |
| (2) Protocol classification independent of mapping, fail closed on unknown | `detect_pinned_aquila_native_protocol` checks source/tool/argv/raw/top/port/parameter evidence without consuming role associations. It returns only `native/custom`, profile `aquila-native-imem-dmem-device-v1`, or `unsupported` with a reason; the native admission requires that result before separately checking associations. No Wishbone or AXI fallback is created. | Met for the exact saved native signature. |
| (3) Actual roles reconcile `two_memory` without guessing physical RAM | Independently pinned source associations put `M_IMEM` at instruction origin and `M_DMEM` plus byte select at data origin, with `M_DEVICE` other. Admission returns `observed_split_roles`, `legacy_two_memory=True`, `legacy_role_disagreement=False`, `physical_storage=unknown`. Separate accepted responders observed a fetch, a load, and the corrected repeated-fetch load/store sequence with independent response pulses. | Met for external native roles; physical storage remains unknown. |

**Decision:** the exact pinned Aquila native **observation-only** profile can
be recorded as P2-A clause-complete at `aa8a014`, with the scope shown above.
This does not close the general P2-A gate for arbitrary selected cores or
SV/VHDL variants. `main.py` has no Aquila public generation selection or
native-to-AXI bridge; the source-only bridge contract is not executed. No
named AXI4-Lite/simple AXI4 Dual support, cache-line conversion, device
access, atomic policy, physical RAM count, P2-B/P4 behavior or parent M2
closure follows from this observation. A changed config, source, patch,
tool artifact, port, parameter or role association must be re-admitted.

The accepted classifier/admission focused pure tests passed at `aa8a014`;
this independent review ran no new tests, HDL tools, simulators or model
calls. No production source, frozen checklist or ledger changed here.

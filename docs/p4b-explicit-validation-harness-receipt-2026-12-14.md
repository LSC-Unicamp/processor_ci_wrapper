# P4-B explicit validation-harness receipt checkpoint — 2026-12-14

Commit `40875cff45b199335d27e78860e1e8cae6d23a33`, with the focused
guard follow-up `fe34b2816bb3edf2ab456622abe7e468eb45226d`, adds a frozen
`ValidationHarnessMachineProfile` and a JSON-compatible
`validation_machine_profile` result field **only** when the caller selects
`validation_backing`. Omitted/default validation retains its prior result
shape. This receipt describes the validator's 32-bit memory harness; it is
not a typed generation-job profile or proof of CPU physical RAM.

## Receipt fields and source pins

`schema_version` is `validation-harness-machine-profile/v1`. The exact fields
are `language`, `external_roles`, `validation_backing`,
`cpu_physical_backing`, `data_width_bits`, `address_unit`,
`address_base_bytes`, `backing_word_bytes`, `capacity_bytes_per_instance`,
`strict_address_checks`, `write_mask`, `system_endianness`,
`memory_clock_edge`, `wrapper_reset_wire`, `memory_reset`,
`startup_sequence` and `harness_source_sha256`. The selected wrapper's
32-bit CORE/DATA ports are checked before the receipt is made. The external
roles are CORE unified for `single_shared`, or CORE instruction and DATA
data for `dual_separate`; the harness choice never changes
`cpu_physical_backing='unknown'`. Width is 32 bits. Addresses enter the
responder as byte addresses with base zero, a four-byte backing word and
4096 bytes per standard instance. The harness sources specify a rising-edge
memory clock. System endianness and startup sequence remain `unknown`.

The profile requires these exact source bytes before build and checks them
again before returning a result:

| Selected language | Source | SHA-256 |
| --- | --- | --- |
| SV | `internal/verification_top.sv` | `3b86c2f115d5dfde03dd95c5989a10554881880dcd501fa625810c685eb389bb` |
| SV | `internal/memory.sv` | `eb742c59324e1ac6435ce8bc1cea5055eb83f79a443f65b7293c5fd82bc2ad4a` |
| VHDL | `internal/verification_top.vhd` | `08b9ce18ae6b655025c697bc263d382780922b09eedf0f19726d4e0f2fec52dc` |
| VHDL | `internal/memory.vhd` | `6860b343fbdfd45596bf18cde7c6bc8efa089d160bb90276bbe6bd4e94cce7c4` |

The pinned standard tops instantiate each memory with `MEMORY_SIZE=4096`
and no `STRICT_ADDRESS_CHECKS` override, so the emitted standard responder
uses the source default `strict_address_checks=False`. This field does **not**
claim strict alignment enforcement. SV byte selects drive per-byte writes;
VHDL retains full-word writes unless its explicit byte-select option is
selected. Both tops wire `rst_n` to the wrapper. VHDL memory has no reset
port. SV memory has no pending-request reset cancellation by default; the
selected bundled-sink path defines `WRAPPER_SV_DUAL_CANCEL_SINK`, which
sets `CANCEL_ON_RESET=1` and wires active-low `rst_n` to both memories. The
receipt records `active_low_pending_cancel` for that source-audited mode,
`none` for VHDL memory, and `unknown` for ordinary SV validation because
caller source/include macro effects are not closed there. It does not infer
CPU reset polarity.

Explicit backing now rejects changed pinned harness source bytes, a requested
32/64-bit role mismatch, incompatible wrapper roles, caller role/width macro
overrides and caller response files before build work. A wrapper whose
`core_data_in_hi` port would trigger a third `HighInstructionMemory` is also
rejected before build on the explicit backing path. The existing
`dual_shared` request remains unsupported without a real arbiter. A compile
failure still carries the receipt after successful admission; a success
status is not needed to state the admitted harness profile.

## Check and remaining boundary

The focused command was:

```text
python3 -m pytest -q tests/test_p1b_validation_backing_choice.py -k 'not real_same_address' tests/test_p1b_vhdl_dual_backing.py::test_dual_image_render_is_distinct_before_compilation
```

Result: **5 passed, 1 HDL test deselected** in 0.15 s. `py_compile` for the
two edited Python files and `git diff --check` also passed. No new HDL run
was made. The tests check the SV Single/Dual and VHDL Single result
projection, default absence, frozen record, source drift, override and extra
high-memory rejection; the existing VHDL Dual pure render check passed.

Outside the bundled-sink mode, arbitrary caller source macro effects on the
SV reset conditional are not source-closed; the receipt therefore leaves
ordinary SV memory reset `unknown`. This remains a finite harness receipt,
not a general effective-job source-closure proof.
P4-B remains **Open**: the typed generation job still lacks one admitted
backing/width/address/mask/reset/clock profile, and physical CPU backing
remains unknown.

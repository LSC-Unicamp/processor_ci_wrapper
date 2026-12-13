# P1-B VHDL strict-address checkpoint

The VHDL bundled `Memory` responder now has a default-off
`STRICT_ADDRESS_CHECKS` generic. When selected, it treats `addr_i` as a byte
address, requires 4-byte alignment, and checks the complete 4-byte beat
against `MEMORY_SIZE` using 33-bit arithmetic before read, write or ACK. An
invalid request has zero read data and no ACK; a sampled invalid request
reports the first alignment/range error. The default branch retains the
historical truncated word index, combinational ACK and edge write. This is
a 32-bit VHDL responder increment, not a 64-bit policy or a real-core
topology claim.

The selected T02x bundled-sink admission in `core/hdl_process.py` pins the
exact bundled memory source. I updated that source hash from
`a476936d...` to `cb3098a0...` after reviewing the default-off branch.
Six directly current-source test pins for `memory.vhd` and five for
`hdl_process.py` were refreshed. The frozen old-job reconstruction and
historical receipt hashes remain unchanged. The T02x delayed-read fixture
patch still finds its original default branch anchors and passed after the
change.

Focused high-risk validation used one pytest invocation: one GHDL analysis,
one elaboration and five short strict/default variants, plus the selected
T02x bundled-memory cancellation run, current-source bundled-sink receipt,
and selected T02x delayed-read run. Command:

```sh
python3 -m pytest -q tests/test_memory_vhdl_strict_address.py \
  tests/test_p2b_t02x_bundled_memory_reset.py::test_actual_bundled_memory_cancels_ack_and_pairs_new_response \
  tests/test_p4c_t02x_effective_sink_receipt.py::test_pinned_job_receipt_names_compiled_sink_and_two_bindings \
  tests/test_p2b_t02x_delayed_read.py::test_selected_t02x_delayed_instruction_and_data_read_once
```

Result: **4 passed in 0.51 s**, GHDL 6.0.0. The strict fixture covers
the last valid word at byte address `0x40` for a 68-byte memory, an invalid
write withdrawn before an edge with no ACK or state change, sampled
misalignment at `0x41`, first out-of-range beat at `0x44`, and 32-bit
address overflow at `0xfffffffc`. The legacy case still acknowledges and
maps misaligned `0x41` to word `0x40`. The resource gate was above 12 GiB
`MemAvailable` and 4 GiB free `/tmp` before GHDL.

Six directly implicated pure preflight cases were attempted; four passed.
The P4-C selected NEORV32 preflight and current-source T02x receipt were
the two initial failures. The receipt was corrected by the exact production
hash update and passed in the focused run above. NEORV32 still fails first
on `main.py` SHA `0cdae95f...` versus current `87439c62...`; that same
failure reproduces on the unchanged foundation and predates this increment.
Three additional P4-A/P0-C pure pin checks likewise fail first on the same
pre-existing `main.py` mismatch on both worktrees. Those unrelated pin
requalifications are outside this P1-B change.

Current source SHA-256: `internal/memory.vhd`
`cb3098a09e0b60e49fdaad8101e5c591efb64c7bfaa920ae3437f0f7ce791216`;
`core/hdl_process.py`
`d430d960542bda99b4be2f4df6a25174ba864e7cd991834632bb24bc03133a7e`.
Python syntax and `git diff --check` passed. P1-B remains Open for the
rest of its frozen seeded response, subword/full-word and verified backing
topology requirements, particularly unsupported VHDL delay/seed and real
image-choice qualification.

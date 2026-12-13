# P1-A SV read-select pin requalification

The selected 32-bit `DECOUPLED_WRITE_OPT_IN=1` SV adapter now drives a full
Wishbone byte select for a read after a partial write. The direct adapter
write–read–write test and its independent delayed-ACK sink passed in the
separate checkpoint `p1a-axi4lite-sv-read-select-2026-12-13.md`. This change
rebases that fix onto the current Phase 1 foundation and updates only live
source SHA pins. No frozen gate, historical receipt, or default adapter path
was changed.

| Current source | Previous SHA-256 | Current SHA-256 |
| --- | --- | --- |
| `internal/axi4lite_to_wishbone.sv` | `b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a` | `0299553c5a0c6541094b4519e1a7b06b793638bf9e5af0c03500a74080a07238` |
| `core/hdl_process.py` | `b428c315fa99ac6a3685f28032b1e8843e9323ed037f8383b2ea41f6c15a58dd` | `2a9c86c8f3c94973cd01b382aac561b9d5c45c26e7b5bedb2837beeced2294a6` |

The selected SV dual bundled-sink source guard in `core/hdl_process.py` now
accepts the edited adapter bytes. Exact current-source pins changed in 27
direct adapter test files and five `hdl_process.py` test files; three of those
five also pin the adapter. The two process-only tests cover bundled T02x
memory and the selected NEORV32 effective job. The file-level diff contains
only SHA literal substitutions. All 30 changed Python files compiled,
`git diff --check` passed, and the focused public SV core opt-in selection
suite passed 27 pure tests.

One selected public generated SV Verilator smoke was considered but not
launched. The existing executable public SV fixtures pin `main.py` to
`0cdae95ff3c5a39be520548c0d291517bd0ef7b600799d6fe4af1d6ede906653`,
whereas this foundation has SHA-256
`87439c628292820f56d6919163c67f95abbd2fbcfe493ea28e319787d74f8892`.
That unrelated preflight mismatch would stop before HDL compilation. The
public selection route has pure evidence; public generated executable
read-select behavior needs a separate pin requalification and run. The direct
adapter result does not qualify the public generated path.

The selected VHDL adapter still has the corresponding read-select omission.
P1-A remains Open for VHDL parity and broader protocol accounting; P4-A
remains Open for its independent public capability requirements.

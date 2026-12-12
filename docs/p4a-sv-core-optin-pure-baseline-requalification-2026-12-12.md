# SV AXI-Lite core opt-in pure baseline requalification

The pure omitted/false core-only render test was introduced at `dd2a763` with
SHA-256 `95176702d610aabf1f0c4ee77990bf8dcfeffedbcff13296862791a25f8e575d`.
The current output has SHA-256
`a6bd2b5008c46fc287ac01439e5b27fda480dfe70b07e7873d1138c7f92cee28`.
Both were generated with the same tiny source, config, and mocked validator in
their respective worktrees. Their complete byte diff is one line in the
Controller port map: `data_mem_sel_i` now connects to `data_mem_sel`. That
production correction was accepted at `22b72e4`. The test retains the old
digest and verifies that removing exactly that one line reconstructs it.
Omitted and explicit-false outputs remain byte-identical to each other.

The old direct-renderer negative also classified VHDL dual AXI-Lite opt-in as
unsupported. Public VHDL dual support was accepted at `4700a9f`, so the test
now checks only its two still-invalid AXI bus cases and matches their current
fail-closed error. The separate VHDL dual opt-in tests retain the positive
selection oracle. The focused pure test module passes; no HDL tool or
simulator was run for this assertion-only update.

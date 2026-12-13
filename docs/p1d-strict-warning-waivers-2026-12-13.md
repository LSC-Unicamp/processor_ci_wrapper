# P1-D strict caller warning-waiver checkpoint

The source audit at foundation `f2c8e68` found two distinct policies in
`core/hdl_process.py`. Compatibility still emits the historical Verilator
`--no-assert`, `--bbox-unsup`, `-Wno-fatal`, four injected defines and listed
warning suppressions, then appends caller flags. Strict omits those built-in
controls, retaining `-DSIMULATION` and `-Wall`; it already rejects exact
caller assertion-disable, blackbox, global warning-fatality, response-file
and historical define controls. Before this change, strict nevertheless
appended every caller `-Wno-*` flag without an explicit review reason. A
warning class could therefore be suppressed under a strict label without a
record of why it was safe for that job.

Strict now requires `strict_warning_waivers` to map every caller `-Wno-*`
token exactly to a nonempty per-run reason, and rejects an unreviewed flag
or unused reason before build work. An approved flag still appears unchanged
in the effective argv. Compatibility requires no map and retains its old
argv. The already accepted real assertion sentinel now supplies reasons for
its five fixture-specific waivers: declaration filename, unnamed generate,
lane width expansion, unused signal and incomplete case warnings. Its
compiled command is unchanged; this increment did not rerun the real
sentinel. Three focused pure command-policy tests passed with six subtests,
covering one approved waiver, an unreviewed waiver in both caller lists,
unused/malformed reasons, no-waiver strict execution and compatibility
passthrough. Python syntax and staged diff checks passed.

A tiny local Verilator 5.054 `-E` probe showed that attached `-f<path>` and
`-F<path>` spellings both fail as invalid options. The existing strict
response-file guard therefore remains exact-token based; this probe did not
compile or simulate RTL. Verilator binary SHA-256 was
`d74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9`.
Changed validator SHA-256 is
`5d30d08abb2ed77baa906f67c8b1527f999a150d0a2bf1a40d327b07e35bb7a1`.

The waiver map records a caller's source-specific reason; it does not prove
that reason correct for an arbitrary external core. The public CLI has no
waiver-map option, so strict CLI calls with caller `-Wno-*` now fail closed.
Other caller define effects, generated-model runtime switches if ever
exposed, selected real-core response parity, broader VHDL profiles and ISA
per-test outcomes still require evidence. P1-D remains Open under the
frozen criterion. No checklist or ledger row was edited.

# Wrapper contracts

This directory holds current descriptions of Wrapper-owned data contracts:

- [Classic Wishbone interface semantics](p0-classic-interface-semantics.md)
  defines the selected synthetic electrical boundary.
- [Wishbone edge profile](wishbone-edge-profile.md) defines request, ACK,
  reset, and delayed-response evidence rules.
- [Local JSON v1 contract](p0b-local-json-contract-v1.md) describes typed
  interface, connection, and result records.
- [ValidationReport projection](validation-report-projection.md) describes
  the opt-in typed view of the legacy validation result.

The machine-readable JSON schemas remain in [`schema/`](../../schema/).

The first three pages retain their original `docs/<name>.md` paths as relative
symlinks. Frozen checklist links and pinned file reads therefore still use the
same bytes. Historical receipts retain their recorded paths under `docs/`.
Moving a dated receipt or altering its pinned inputs requires a separate
comparison; a directory change does not revise its result.

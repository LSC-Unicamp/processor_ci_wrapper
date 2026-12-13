# P1-A VHDL read-select current-source pins

The selected VHDL AXI4-Lite adapter correction in
`p1a-axi4lite-vhdl-read-select-2026-12-13.md` changed the current source
SHA-256 from
`5bc44e0de92a13abe76556ef1df5cb3be43ea0835abec34ffb092f7a025c440b`
to `e78076a481522858fe9cb8524c9b986d5eb802754333dee0cf6c713512e99c69`.
This checkpoint changes only that literal in 19 active test preflights. The
selected `core/hdl_process.py` guard has no VHDL adapter hash, so it is
unchanged. Historical receipts and the frozen checklist and ledger are
unchanged.

All 19 modified test files passed Python syntax compilation and
`git diff --check`. Six focused pure public VHDL core opt-in tests passed;
the one generated-wrapper GHDL case was deselected. That executable case
still pins `main.py` to
`0cdae95ff3c5a39be520548c0d291517bd0ef7b600799d6fe4af1d6ede906653`,
while this foundation contains
`87439c628292820f56d6919163c67f95abbd2fbcfe493ea28e319787d74f8892`.
This unrelated preflight mismatch would stop before HDL compilation. It was
not changed here, and no simulator job ran.

The corrected direct VHDL adapter has one focused independent-sink result.
Public generated VHDL executable behavior and broader P1-A/P4-A qualification
remain open under the existing criteria.

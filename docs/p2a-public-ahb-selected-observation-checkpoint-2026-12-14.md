# Selected public AHB Single observation checkpoint

Risk was high public generation admission. The true-only generated AHB Single
route now observes its authored, unprepared selected top before rendering:
Verilator JSON for SV or GHDL semantic XML plus synthesized widths for VHDL.
The new admission requires fresh selected-source hashes, the exact 13 CPU
ports including one-bit `clk_i` and `rst_ni`, separate `ahblite-master32`
protocol classification, and an explicit unified CPU role receipt. It rejects
`two_memory=true`; when the legacy field is false or absent it retains
`physical_storage=unknown`. The route does not infer a physical RAM count or
qualify AHB timing. Omitted and false selections skip observation. Selected
source preparation, extra flags and generic/parameter overrides outside this
finite fixture are rejected rather than silently observed under different
inputs.

The focused SV public-route case passed one real selected-top Verilator
observation and generated-wrapper render. The exact SV fixture from
`tests/test_p1a_ahb_public_profile.py` was 514 bytes, SHA-256
`16c2e6f06d591083f6e7ec907b85afedf3cdd4cee66f4b3b8a0bf0b10ed55d59`.
The first paired invocation was
`python -m pytest -q tests/test_p1a_ahb_public_profile.py -k test_selected_ahb_profile_forwards_both_guards`;
the SV case passed and the VHDL case failed before rendering. Preflight had
15,492,060 KiB MemAvailable and 10,192,596,992 bytes free in `/tmp`.
The first VHDL mismatch was the existing observer's rejection of grouped
`clk_i, rst_ni : in std_logic` at `rst_ni`: its GHDL XML carries a subtype
reference rather than a second inline subtype declaration.

One authorized diagnostic command, `ghdl file-to-xml --std=08` on that exact
745-byte VHDL fixture (SHA-256
`d8e22a3ea9da832203ec9e1fc79b177887f64971901a5d4ca3a37643c329b699`),
exited 0 in 0.06 s at 7,192 KiB peak process RSS. The raw XML SHA-256 is
`a623e4d52d45a9e0b48eb4b1f2ab956c79e22d73143b0dd11191d8bdb5597548`;
it is stored byte-for-byte in deterministic gzip form at
`tests/fixtures/p2a_ahb_grouped_vhdl_ghdl.xml.gz` (compressed SHA-256
`5ccd3b17a868ef78570e8b9d46a20f4100517a94d1101d49f779b550faf021af`).
The XML identifies `rst_ni` as a same-line subtype reference to `clk_i` and
`HBURST` likewise references `HSIZE`, with matching owner/port type IDs. The
observer now resolves only that verified prior declaration shape; absent,
forward, cross-line, changed-mode or changed-type references fail closed.

The one authorized VHDL-only retry used
`python -m pytest -q 'tests/test_p1a_ahb_public_profile.py::test_selected_ahb_profile_forwards_both_guards[True]'`.
Preflight had 15,367,996 KiB MemAvailable and 10,147,467,264 bytes free in
`/tmp`; the pytest process took 0.43 s and peaked at 61,808 KiB RSS. GHDL
XML and synthesis completed, but the public route still rejected before
rendering because the new exact-port comparator used SV uppercase names while
GHDL returns lowercase VHDL identifiers. No third HDL observation ran. The
source-only comparator now folds expected names only for VHDL, and a pure
VHDL evidence control checks the exact lowercased profile and a changed width.

Four focused pure tests pass, including source-drift, legacy conflict, public
pre-render refusal and grouped XML reference controls. Python syntax and diff
checks pass. The SV public route has executable admission evidence; **the
final VHDL public route is not yet requalified after the casefold correction**.
It needs one separately authorized selected public GHDL observation before
claiming that path works. Frozen P2-A stays Open; no checklist or ledger row
changed.

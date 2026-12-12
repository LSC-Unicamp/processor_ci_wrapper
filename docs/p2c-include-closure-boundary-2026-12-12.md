# P2-C distinct include-file promotion boundary — 2026-12-12

## Question and exercised route

Does the public legacy `build_wrapper` route detect byte drift in a distinct `.vh` file included by a selected `.sv` top, when the header is neither an authored selection nor a regular RTL validation source? The pure synthetic test selects `chip.sv` only, with `` `include "width.vh" `` and `-I` from an authored `include_dirs` entry. The top uses `CHIP_WIDTH`, which the header defines. Config, top, interface metadata and connections are deterministic. The destination starts with known-good bytes.

The test executes public `build_wrapper`, real `process_verilog` path construction and dependency discovery, the source/config checks, candidate rendering, simulated validation, and candidate promotion. It mocks the external Verilator preprocessing subprocess with fixed top-module output and mocks `simulate_to_check` with a callback. No HDL tool, model or simulator runs. The preprocessing mock confirms the selected top and include directory reach the command and sees the original header bytes. The validation callback also sees the original header bytes, then changes **only** that header in the adversarial run and returns success.

## Observed boundary

The real `process_verilog` discovery walks `.v`, `.sv` and `.vh` candidates, but its module-name search does not identify this macro-only header. More decisively, `_build_wrapper` filters its resolved validation list to `.sv` and `.v` before taking the regular RTL source snapshot; the header is absent from the validation callback's `files` list. `selected_input_hashes` covers the config and selected top, not the header. Thus the header's bytes are outside both checks in this fixture.

The unchanged control promotes the candidate. With header drift during mocked successful validation, the public route also returns normally and replaces the known-good destination with **identical candidate bytes**. Config and selected top stay byte-identical; the header digest changes. The passing adversarial test exposes an accepted-drift gap. It is not a correction or a real simulator success claim. It does not establish that the discovery heuristic captures arbitrary includes or that the generated candidate depends on this header. P2-C stays open.

## One finite recommendation

For jobs that explicitly select include files, add a separate source-root-relative `include_files` list and snapshot each named regular file's SHA-256 before preprocessing. Reject missing, nonregular, escaping or duplicate canonical paths; require each entry to name one file directly, so ambiguous include-directory resolution fails closed. Recheck those same canonical paths immediately before `os.replace` and preserve known-good output on drift. This bounds the guard to declared includes; it does not claim an automatic complete include closure. A correction test should change this adversarial case to require rejection while retaining the unchanged promotion control.

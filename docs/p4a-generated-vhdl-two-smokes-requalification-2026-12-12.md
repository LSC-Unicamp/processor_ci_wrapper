# Generated VHDL AXI4-Lite core smoke requalification

Date: 2026-12-12. This focused check starts from integrated Wrapper foundation
`df5e89b0dfe5cce46fca0937baf18d32a07b5113`. The later P2-C candidate
integrity change made the `main.py` pins stale in both generated VHDL tests;
the earlier P2-B and VHDL opt-in integrations also made the legacy core smoke
`core/make_wrapper.py` pin stale. This commit updates only those exact pins:
`main.py` SHA-256
`ff33a0dc6874017983ca36c899c978987bfd4e4154ad51bd947364ee312d8be5`
and `core/make_wrapper.py` SHA-256
`60b73c7aef0254479c8f63a497cbdf5aaebd2427982d56c33c4a7feaaaf1dcc0`.
The other adapter, template and bus-definition pins still match.

Thirty-five focused pure SV/VHDL public-route controls passed with the one
VHDL HDL case deselected. Launch preflight found 23,980,019,712 bytes
MemAvailable and 16,089,710,592 bytes free in `/tmp`, above the 12 GiB and
4 GiB thresholds. Each real GHDL test used its own temporary build root and
ran once, serially. The legacy-default generated core smoke passed one
analysis, elaboration and short idle run with `GENERATED_VHDL_CORE_SMOKE_PASS`,
7,128 KiB peak process RSS and 8,897 scratch bytes. The selected public
core-only `DECOUPLED_WRITE_OPT_IN => true` smoke passed the same stages in
its separate root, with 7,868 KiB peak process RSS and 8,959 scratch bytes.
No failure or retry occurred. Syntax and staged diff checks passed.

These are two pinned generated-wrapper syntax/idle results. They do not
establish AXI4-Lite transaction behavior, dual-memory selection, broader
parameter support, P2-B/P4-A closure, or a new frozen gate.

# P2-B strict adapter prompt correction

The pinned prompt audit found contradictory Wishbone/AHB/AXI instructions and
AXI burst/LAST names that are absent from the selected AXI4-Lite adapter.
`strict_bus_type=True` now replaces only the AHB and AXI prompt preamble with
an instruction to map the ports in the displayed adapter declaration. The
AXI prompt identifies that adapter as AXI4-Lite. The existing adapter
declaration, processor and memory interface inputs, and output format remain
in the sent prompt. Wishbone strict routing and all omitted/false strict
routes retain their previous prompt bytes.

The focused pure mocked tests compare the displayed AHB and AXI port sets
against the current SV/VHDL adapter source declarations (22 AHB and 30
AXI4-Lite ports in each language). They check removal of the conflicting
required/optional lists and AXI burst/LAST names, exact prompt dispatch,
legacy AHB/AXI byte preservation, public route behavior, and fail-closed
unsupported family handling. `python -m pytest -q
tests/test_interface_resolve_strict_bus.py
tests/test_strict_bus_generation_route.py` passed **55 tests and 27
subtests**. Python syntax and whitespace checks passed. No model or simulator
was run.

This corrects only the strict prompt text at the current source pins. It
does not validate a model response, prove electrical or timing behavior,
publish a general typed connection plan, or close P2-B/P4-A. The legacy
prompt text remains available for compatibility and retains its documented
audit finding.

# P1-D public strict warning review route

At Wrapper foundation `1488505`, the validator API already required an exact
`strict_warning_waivers` reason for each caller `-Wno-*` flag in strict SV
mode, but `main.py --validate` had no way to supply that map. The public route
now accepts repeatable `--strict-warning-waiver=WARNING=REASON` alongside
`--extra-flag=-Wno-WARNING`. It forwards the exact per-run reason map to the
existing validator. Names must be nonempty warning names, reasons must be
nonblank, duplicates and `fatal` are rejected, and the two selected warning
sets must match. The option is rejected for compatibility mode, VHDL and
generation. These checks happen before validator build work. Omission leaves
the old public kwargs and effective command unchanged.

Source-bound selected-job review sets the scope. The pinned Ibex public CLI in
`scripts/p0c_ibex_validate_cli.py` selects compatibility mode with
`-DPIPELINED_WISHBONE` and no caller warning waiver. The saved F03x VHDL job
in `docs/p4c-f03x-typed-route-compare-2026-12-10.json` selects VHDL-2008,
`-frelaxed`, `-Wno-hide`, `-fsynopsys` and a `PIPELINED_WISHBONE` generic;
that job is outside the currently implemented strict VHDL default-library,
default-generic, no-caller-flags profile. The real NOEL-V AHB receipt uses
source libraries and a work library in its prepared GHDL job. The public
waiver route does not change any of those selected jobs or review their
source-level macro effects. A reason is an attributed policy decision; its
correctness for external RTL still requires source-specific review.

Two focused pure CLI tests, with rejected-option subcases, and the existing
directly implicated VHDL kwargs test passed: `3 passed, 5 subtests passed`.
Python syntax and diff checks passed. No simulator or HDL build ran, and the
effective strict SV command construction was unchanged.

The paired four-event SV/VHDL directed receipt establishes behavioral status
parity only for one synthetic classic 32-bit bus profile. The strict VHDL
positive and assertion-negative receipt establishes status classification for
that same selected fixture. Neither exercises a real core's accepted
requests, responses, final ISA state or generated wrapper. Under original
Phase 1 §1D and M1 acceptance, a source-pinned real-core response and
per-test outcome comparison is still needed before claiming supported-profile
parity. This public routing increment leaves P1-D and M1 Open and does not
change the frozen checklist or gate criteria.

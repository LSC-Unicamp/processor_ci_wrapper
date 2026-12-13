# P1-D selected strict VHDL runtime checkpoint

`simulation_mode=strict` now runs a bounded VHDL-2008 GHDL job with its
default work library and generic values. It rejects caller tool/include
flags, source-library maps, generic overrides, `93c`, and the bundled T02x
sink before build work. Its runtime argv adds `--assert-level=error`, so
error/failure assertions stop the run. The VHDL compatibility path retains
its prior argv and options. The public `--validate --simulation-mode strict`
route now reaches this same API profile instead of rejecting VHDL outright.

One source-pinned synthetic four-event VHDL job returned `pass` at `directed`,
with four accepted/response events, one signature, one completion and no
first mismatch. A separate source assertion mutant of the same fixture
returned `runtime_error` at `runtime`, with
`P1D_STRICT_VHDL_ASSERT_SENTINEL` in the failure reason, no signature and a
failed directed status. The v1 legacy-result projection classified the
positive as `directed` and the assertion case as `failed`, both without
contract issues. Both runtime commands contained `--assert-level=error`.
The focused real GHDL test passed once in 0.20 s (end-to-end elapsed 0.46 s,
peak process RSS 42,484 KiB). Launch preflight observed `19,882,440 KiB`
MemAvailable and `14,745,518,080` free bytes in `/tmp`.

The strict SV caller guard also now rejects the exact `-Wno-fatal` token in
both caller flag lists before build work. Verilator's local `--help` option
meaning is to make warnings globally nonfatal, which would undo the strict
built-in warning-failure choice. Compatibility still forwards that token.
The existing strict source guards for `--bbox-unsup`, assertion-disable and
assertion-failure controls, response files, and the four historical defines
remain in place. Focused mocked command/CLI checks passed (4 tests, 7
subtests) after this guard change; the real VHDL path has no caller flags and
was not rerun for this SV-only guard.

Foundation commit: `dbdc333`. The pinned positive fixture SHA-256 is
`167a167327618feb215a604933595739a0da1dd1278d4179d8949986897b91ab`;
the selected `memory.vhd`, image, VHDL top harness and testbench hashes are
recorded in [the focused test](../tests/test_p1d_strict_vhdl_runtime.py).
The test SHA-256 is
`bc49e1f51133d03175132a8f0c84903a3920298657bdff6bfcdf323c5dcaa87f`.
GHDL 6.0.0 at `/usr/bin/ghdl` had SHA-256
`6e1c1ea01a4bb1238e146d81d1f45432e04e4bd265a495f95abab17143fe179d`.
Python syntax and diff checks passed.

This establishes assertion execution and structured failure for one selected
32-bit synthetic VHDL profile. Source-level meanings of arbitrary caller
macros and individual warning waivers still need reviewed, pinned evidence;
the retained `-DSIMULATION` SV define is source-dependent. Strict VHDL
custom libraries/generics and `93c` remain unsupported. Real-core
accepted/response parity, per-test ISA outcomes and broader supported-profile
agreement remain unproved. P1-D stays Open under its frozen criteria; this
lane did not edit the checklist or ledger.

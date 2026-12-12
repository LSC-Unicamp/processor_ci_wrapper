# P4-A public SV core feedback binding checkpoint

Foundation: `711fa06`. The requested coordination file
`coordination/wrapper-inspector-parallel-lanes-2026-12-10.md` was absent from
this worktree and from `/home/gabcro/orca`; the existing stimulus checkpoint
was read. The fixed 13-row ledger and F03x simulation-only disposition are
unchanged. P2-B and P4-A remain Open.

The public authored `decoupled_write_opt_in=true` route now passes an explicit
generator flag for one SV AXI-Lite core. The generator accepts only exact,
unique mappings from the eight adapter output nets to same-named Processor
input ports: `AWREADY`, `WREADY`, `BRESP`, `BVALID`, `ARREADY`, `RDATA`,
`RRESP`, and `RVALID`. It rejects absent, wrongly directed, duplicate, or
ambiguous ports and mappings. Omitted and false generator calls retain the
pinned baseline byte hash
`90aebd6b7b554f7658e2bd5f37bfa1bb96e24401966d5c4a794f85574ead9cba`
for the fixture instance, assignments, and declarations. Public preflight
remains in place.

The prior stimulus checkpoint's temporary expression mapping and its failed
duplicate-declaration compile remain historical failures. This attempt used
the original bare-identifier map with production feedback binding.

Direct pure checks passed: seven cases in the owned runtime test covering
eight emitted bindings, false/default bytes, and six invalid mapping or port
shapes. The existing `tests/test_make_wrapper.py` passed eight cases. Syntax
and diff checks passed.

At launch, `MemAvailable` was 26,100,904 KiB and `/tmp` had 16,152,977,408
bytes free. Source SHA-256 pins were:

| Source | SHA-256 |
| --- | --- |
| `main.py` | `6fbf107ed99d9195bbba95a94539158a311624aeb1b81598e336a20770e0a981` |
| `core/make_wrapper.py` | `fb970c0fa4120f4ff566a4242be41fb38ec5603bece943e83c2c610b54e54b96` |
| `core/bus_defines.py` | `e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5` |
| `templates/wrapper_sv.j2` | `4313cbbd271491b618e3a62e37f9976835ed99ea4142c192a2475ea49548f9c3` |
| `internal/axi4lite_to_wishbone.sv` | `b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a` |

The one resource-gated executable test was invoked as:

```sh
python -m pytest -q -s --basetemp=/tmp/p4a-public-sv-core-feedback-task_08f228814faf tests/test_p4a_axi4lite_public_sv_core_optin_runtime.py::test_public_generated_sv_core_optin_runtime
```

It used the isolated scratch root `/tmp/p4a-public-sv-optin-6sysheyz` and
compiled with this exact argument vector:

```json
["/usr/bin/time", "-f", "%M", "-o", "/tmp/p4a-public-sv-optin-6sysheyz/peak-rss-kib.txt", "/usr/bin/verilator", "--binary", "--timing", "--Wno-fatal", "-j", "1", "-DSIMULATION", "--top-module", "tb", "--Mdir", "/tmp/p4a-public-sv-optin-6sysheyz/obj", "/tmp/p4a-public-sv-optin-6sysheyz/tb.sv", "/tmp/p4a-public-sv-optin-6sysheyz/output/fixture.sv", "/tmp/p4a-public-sv-optin-6sysheyz/source/fixture_core.sv", "/home/gabcro/orca/workspaces/processor_ci_wrapper/wrapper-p4a-public-optin-feedback/internal/axi4lite_to_wishbone.sv"]
```

The only run argument vector was
`["/tmp/p4a-public-sv-optin-6sysheyz/obj/Vtb"]`. Compilation and simulation
passed. Peak compile process RSS was 399,340 KiB; scratch measured 865,273
bytes before temporary cleanup. The bench reported AW acceptance cycle 2, W
acceptance 8, one WB request 9, one ACK 13, B first valid 14, consumption
22, and eight held B cycles. It checked one request, ACK, and B response,
stable WB payload until ACK, and no duplicate request or response after
consumption.

This qualifies only this generated SV single-core AXI4-Lite opt-in fixture.
It does not close P2-B or P4-A or establish general AXI4 support.

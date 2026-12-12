# P4-A simple AXI4 adapter boundary

This source-only audit pins `internal/axi4_to_wishbone.sv` at SHA-256
`4fc2bf8117c14e8395cb50b487951682929d3f463fd3c9fac8900405a5e0d46a`
and `internal/axi4_to_wishbone.vhd` at SHA-256
`60e104269a9ddd676cd26ffa893e865fe67bfa8d54fcdbfefb64bf67b589e8db`.
It addresses the existing `axi4_to_wishbone_simple` modules and their
core/data snippets in `core/bus_defines.py`, within frozen P4-A and P2-B.
No simulator or generated-wrapper run was performed for this audit.

| Boundary | Source evidence | Current classification |
| --- | --- | --- |
| Representable transaction | Both module port lists contain address, one data value, byte strobes, ID and READY/VALID signals, but have no length, size, burst or last-beat ports (`internal/axi4_to_wishbone.sv:9-49`; `internal/axi4_to_wishbone.vhd:15-67`). The FSMs issue one WB request and then one response (`internal/axi4_to_wishbone.sv:99-138`; `internal/axi4_to_wishbone.vhd:138-188`). | A multi-beat request cannot be represented by these ports. Full AXI4 burst behavior is unsupported by this simple interface; no supported subset has been dynamically qualified. |
| Write-channel arrival | Both IDLE branches select a write only when AWVALID and WVALID are high together, then capture both fields (`internal/axi4_to_wishbone.sv:99-105,157-169`; `internal/axi4_to_wishbone.vhd:140-147,217-242`). | Independent AW/W arrival is not captured by these simple modules. The accepted AXI4-Lite opt-in checks apply to different modules. |
| Read data after WB ACK | SV latches WB_RDATA on a read ACK and drives that register during its read-response state (`internal/axi4_to_wishbone.sv:85-88,153-155`). VHDL drives AXI_RDATA directly from WB_RDATA even while AXI_RVALID is held until RREADY (`internal/axi4_to_wishbone.vhd:117-124,170-185`). | VHDL response-data stability after the slave releases WB data is source-risk evidence only. A bounded independent-sink simulation is needed to measure the first differing edge. |
| Error response | Both simple modules expose only WB_ACK, not a WB error input; their AXI response codes are constant success values (`internal/axi4_to_wishbone.sv:21-25,33-38,40-49,79-88`; `internal/axi4_to_wishbone.vhd:31-37,47-67,117-124`). | Error-to-response mapping is unavailable for this interface. |

The existing SV core and data adapter strings used the same instance name
and connected four undeclared W-channel signals each (`core/bus_defines.py`
before `3d80363`). Commit `3d80363` adds the missing local declarations
and gives the data instance a distinct name. One pure regression test checks
that every AXI connection has one local declaration and the two snippets
have different instance names. It passed after failing on the missing
W-channel declarations before the correction. This is a structural repair,
not a generated-wrapper compile or protocol pass.

A finite next runtime check can instantiate each pinned simple adapter with
an independent delayed-ACK WB sink: present AW before W to test channel
capture, and separately return read data on ACK then change WB_RDATA while
RREADY is low to check response stability. The selected test must record
per-channel handshakes and first divergence, and must not infer burst
support from a one-beat result. No such run is claimed here.

P4-A and P2-B remain Open. No new support declaration, gate, or phase is
introduced.

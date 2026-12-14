# Pinned PicoRV32 resolved parameter admission

Foundation: `0907596`. Inspected `core/checked_sv_instance.py` SHA-256
`479348610f8c3cc66d71e5eca597f437b9e4462f1698ed35200c248e69f842c6`
and `core/verilator_port_evidence.py` SHA-256
`7534d810736830b0c7811deb7506b5ec1fe1c920aeb8fdab4b5d3b9fb05f49ec`.
The pinned Pico source remains SHA-256
`0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622`.

The selected `picorv32_wb` direct route now requests strict resolved
parameters from its existing Verilator JSON observation. Before rendering,
it requires every one of the 25 authored `-G` names and resolved values to
equal the explicit source-header overrides. It also requires the three
source-local parameters at pinned lines 2989–2991: `IDLE=0`, `WBSTART=1`,
`WBEND=2`. Missing, duplicate, changed, extra or unsupported records reject.
The source hash already guards the declaration and localparam bytes. Generic
checked-instance and omitted public paths do not request this strict proof.

The first affected selected Pico test failed on the initial exact-25-total
assertion: Verilator legitimately included the three localparams. After the
source-grounded correction, the one authorized targeted retry passed along
with the pure missing/extra/value controls (`2 passed`). Resource preflight
before the first attempt showed 14,657,100 KiB MemAvailable and 8,467,492,864
bytes free in `/tmp`. These were JSON observation and lint checks, with no
simulation or new schema probe. Syntax and diff checks passed. P2-A remains
Open; this proves only the exact pinned Pico public direct profile.

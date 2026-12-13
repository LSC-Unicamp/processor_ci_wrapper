# P1-A selected public VHDL AXI4-Lite read select

The selected public generated VHDL core test previously stopped at its
`main.py` preflight: it pinned
`0cdae95ff3c5a39be520548c0d291517bd0ef7b600799d6fe4af1d6ede906653`
while the current source is
`87439c628292820f56d6919163c67f95abbd2fbcfe493ea28e319787d74f8892`.
The other four active source pins matched. I changed only that current pin
and added `core_sel = x"F"` to the independent sink's read request check.
Its preceding partial write already requires `core_sel = x"E"`, and the
sink already checks stable fields until delayed ACK.

The single focused command was
`python -m pytest -q -s tests/test_p4a_axi4lite_public_vhdl_core_active.py::test_public_vhdl_active_generated_wrapper_once`.
The test's 12 GiB `MemAvailable` and 4 GiB `/tmp` launch gates passed. Its
one GHDL analysis, elaboration and run passed in a 0.17-second pytest call.
The fixture asserted one selected true opt-in adapter, one completed
AW/W/B write and AR/R read, two Wishbone requests and ACKs, write select E,
read select F, and no changed request fields before either ACK. Peak process
RSS was 7,804 KiB and scratch files occupied 14,317 bytes. The captured
output is `/tmp/p1a-vhdl-public-core-requal-1213.log` (SHA-256
`0a51ed5dc44f9224167a24c7fd2c8443402a6faba1fb02a41f496c05d8315b24`).

The exact current source pins were `main.py`
`87439c628292820f56d6919163c67f95abbd2fbcfe493ea28e319787d74f8892`,
`core/make_wrapper.py`
`522c30bad86476fcd88c756b37ee05f692249a0131653ccd2c2955c62137e2ca`,
`core/bus_defines.py`
`e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5`,
`internal/axi4lite_to_wishbone.vhd`
`e78076a481522858fe9cb8524c9b986d5eb802754333dee0cf6c713512e99c69`,
and `templates/wrapper_vhdl.j2`
`178b0f999f5a27f5cd9e368e87213c6046af262292f263057f92342f59a5fdf3`.
Python syntax and diff checks passed.

This qualifies one 32-bit selected public generated VHDL core-only
write/read sequence. It does not establish every AXI4-Lite order, width,
reset or topology; P1-A and P4-A remain Open under the frozen criteria.

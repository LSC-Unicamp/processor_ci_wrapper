# Selected NEORV32 same-address image checkpoint

The migrated RV-Bench `config/cores/neorv32.json` at SHA-256
`9077b2f91b1e5d154ed38bf36a9b173d4c19cc15c3b3a9529a7e9d720705efba`
selects the exact true-only, 47-generic, 13-role record bridge. All 20 source
hashes passed its existing preflight; the GHDL binary SHA-256 was
`6e1c1ea01a4bb1238e146d81d1f45432e04e4bd265a495f95abab17143fe179d`.
The public generated wrapper was SHA-256
`64493e3971552f754a24c9d9334aef64a1d9127ef711342af9586e7f1d5fcc1c`.

Source inspection pinned the standard `internal/verification_top.vhd` at
`08b9ce18ae6b655025c697bc263d382780922b09eedf0f19726d4e0f2fec52dc`
and `internal/memory.vhd` at
`a476936d633c9620468a414ad440c6e051dfb06aa87578e05e0bc150d60e783d`.
The top connects `MainMemory` to `core_cyc/core_stb/core_addr/core_data_in/core_ack`
and `SecondMemory` to the independent `data_mem_*` signals. Its selected
`data_memory_file` path changes only the second instance's `MEMORY_FILE`
generic. No routing edit was needed.

One pure source/image contract test passed. One GHDL test then rendered the
selected wrapper through the public build function with only the standard
validator mocked, and called `validate_wrapper_simulation` with the standard
public VHDL verification top and memory instances. The instruction image
contained `00002103`, `02202E23`, `0000006F` (`lw x2,0(x0)`,
`sw x2,60(x0)`, loop) and had SHA-256
`18b8d34bd31a7373d782b24f7cfbb18006830efef0840c0bccca8a0954f7c11d`.
The data image contained `00000005` at the *same address zero* and had SHA-256
`676c70f4e9eb3437b20f7711cb2b3692f0a7f986015e09462564e885aa3e1433`.

The validation result was `status=pass`, `stage=signature`, with the standard
monitor stopping at 165 ns. Independent settled rising-edge replay of the
38,326-byte VCD (SHA-256
`6a35d115fd0a54964e6478d5e5845ca2bfb8540e254f95746df5336844cadcbd`)
found exactly one qualifying core read ACK at 35 ns for address zero returning
`0x00002103`, one qualifying data read ACK at 95 ns for address zero returning
`0x00000005`, and one qualifying data write ACK at 155 ns for address `0x3c`
with data `0x00000005`. The test checks both distinct read values and the
final write; the signature alone is not its topology oracle.

At launch, MemAvailable was 23,670,760 KiB and `/tmp` had 15,842,197,504
bytes free. The one focused pytest invocation took 0.39 s with peak
process-tree RSS 52,696 KiB and 69,473 bytes of private scratch. The raw
result, GHDL output, exact images, rendered top and VCD remain under
`/tmp/neorv32-selected-topology-run/`. The post-run source change only
records event times and requires exactly one event of each observed kind;
those checks were replayed against the saved VCD without another HDL run.

This is one selected real CPU, same-address image case with immediate ACKs.
It does not establish general split-memory topology, arbitrary images,
delayed memory responses, ISA correctness, or a release edition result.

# P4-B synthetic split memory with a 64-bit data port

The focused fixture `tests/test_split_64bit_data_memory.py` pins the
synthetic `processorci_top.sv` at SHA-256
`44207bbfa1038bbf92c7bdc0ea350c9e879258d42778081366f288aa140aa285`,
`internal/memory.sv` at
`efaef60fbe06a7ebc9cb642fa9b5442d8cd83943fd27add9dbc091d709d19a5a`,
and `internal/verification_top.sv` at
`372699011fc583c7966d0aca6b2a0c1b3fddf387998e5ed43d56db6848290081`.
It calls the normal SV validator with `second_memory=True`,
`data_memory_width=64`, and separate disposable images. At word index 8,
the core image contains `0xA1B2C3D4`; the data image contains low word
`0x11223344` and high word `0x55667788`.

The synthetic master issues same-address reads on its 32-bit core and
64-bit data ports. It emits the signature only if the core read returns
`0xA1B2C3D4` and the full data read returns `0x5566778811223344`.
The validator's 32-bit `soc_main.cpp` trace tap sees the data port's low
word only; the full-width comparison is inside this synthetic master.
The response monitor checks four completed core/data events: the two
reads at cycle 12 and signature writes at cycle 14, with no stalled or
unsolicited response violation. The final validator result is `pass` at
runtime with `signature_found=True`, `smoke_only=True`, and directed status
`unknown`.

On 2026-12-12 the first real Verilator build/run reached that signature
result but the Python test then failed because it looked for a compile
define in the result's runtime executable command. The test assertion was
corrected without changing the fixture or production code. A second build
and run passed the complete focused test (`1/1`). Both runs used disposable
directories. Syntax and whitespace checks passed.

This demonstrates one selected synthetic split backing arrangement with
different core/data images and widths. It does not establish a 64-to-32
core bridge, any real-core topology, physical RAM implementation, ISA
behavior, or wider P4-B/M1/M2 qualification. P4-B remains Open.

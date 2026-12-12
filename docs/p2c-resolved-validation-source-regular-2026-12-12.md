# P2-C resolved validation source boundary

This finite correction starts from Wrapper foundation
`af5a7d6cf5be6b30ff54dcee33f0cda873f001bd`. After HDL discovery and
preprocessing, the public generation route now requires every path in the
final validation RTL list to be an existing regular file. It hashes each one
through a descriptor opened without following its final symlink and checks
the same condition and bytes again before candidate promotion. The earlier
processed-unit guard is retained. A missing discovered path, directory, or
final-component symlink fails before rendering or validation.

The mocked public-route regression uses one selected top and one separately
discovered helper. The regular control promotes the staged candidate. Missing,
directory, and symlink helper variants leave the known-good wrapper intact
without reaching validation. Replacing the helper with a symlink during
successful mocked validation also blocks promotion. The test checks that
canonical config and selected top bytes stay unchanged.

This check does not establish that the resolved source list contains every
consumed include, nor does it atomically bind the validator's reads or the
last digest check to `os.replace`. It supplies no expected digest for a
legacy generated wrapper and does not prove broad known-good regeneration.
No model, HDL compiler, or simulator was run. P2-C remains **Open**.

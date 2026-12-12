# Bounded real SV include guard check

This check exercised the opt-in `source_tree_integrity=True` public generation
path on Wrapper foundation `6cf791f`, before later `main.py` and
`core/hdl_process.py` changes. It pins those historical run sources as:

| Source | SHA-256 |
| --- | --- |
| `main.py` | `8851b66e2fb9ce1a1723a41c63e297e88a513e61f7b4c5fafe4f3d903077a295` |
| `core/hdl_process.py` | `b37da2fa596a805e09b78e6ff63b4a0d366c5ba2bd3df11f01c7fbf2be0925c8` |
| `core/source_tree_integrity.py` | `b9e00825811395462e224df97081043d7b7f1550e15004491d0c33988f8a9c24` |
| synthetic known-good wrapper | `93ca9c121aa704727caa7d74fd4d17a59f424162f76efa31c37afa53f75d7a13` |

The selected `top.sv` has a literal `include "shared.vh"`; the selected
`selected/shared.vh` includes `nested/deep.vh` and supplies the 32-bit value
`0x00000005`. A different `other/shared.vh` supplies an 8-bit value and stays
in the copied tree, outside the chosen include directory. The actual
Verilator `-E` preprocessing selected the 32-bit value. The test observed
that both header files reached the private source tree with their original
bytes. It then changed only the original nested header before the real
model-free validation compile. Validation passed with the private source
copy, but public promotion rejected the changed original tree, preserving
the prior valid wrapper bytes. The renderer was deliberately fixed to the
accepted synthetic known-good wrapper so this test isolates source-copy and
promotion behavior rather than generator mapping.

The [raw checkpoint](p2c-real-sv-include-guard-checkpoint.json) retains the
private path, exact 51-argument validation compile argv, runtime argv,
return codes and structured result. Both commands returned zero; the result
was `pass` at runtime with signature smoke. The opt-in pytest passed one real
test in 5.15 seconds; the outer process peak RSS was 347,356 KiB and elapsed
time 5.34 seconds. A separate pure invocation passed three cases and skipped
the real case. The pure negatives reject absolute and parent-escaping
includes before preprocessing while keeping the prior output. The existing
`test_p2c_source_tree_integrity.py` unchanged control supplies the paired
promotion case.

This proves the finite copied-tree behavior for this literal, in-tree SV
fixture. It does not prove general Verilator include-manifest completeness,
out-of-tree/generated headers, same-user writes through private open file
descriptors, deterministic generated bindings, protocol behavior, or P2-C
closure. The historical run receipt remains pinned to `6cf791f`; later
current-source test pins require separate requalification.

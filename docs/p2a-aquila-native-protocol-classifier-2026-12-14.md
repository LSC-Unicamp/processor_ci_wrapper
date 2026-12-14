# Pinned Aquila native protocol classifier

Foundation: accepted Wrapper `c8c63aa`. The new
`core/aquila_native_protocol.py` classifies the saved Verilator original-top
observation as `native/custom`, profile
`aquila-native-imem-dmem-device-v1`, only for the exact pinned 27-source
`SIMULATION` selection. It checks config, checkout, patch and tool hashes,
ordered source pins, exact JSON argv and raw JSON/meta hashes, top/child
provenance, all 21 port names/directions/widths including scalar `clk_i` and
`rst_i`, and resolved `HART_ID=0`, `XLEN=32`, `CLSIZE=256` values. Missing,
malformed or changed evidence returns `unsupported` with a reason.

The classifier consumes the tool/source evidence without reading role
associations or choosing connections. `AquilaNativeTopAdmission` now requires
an identified classifier result before its separate source-association and
role-topology checks, and carries the resulting `ProtocolDetection` in an
appended optional field. A changed association can leave native protocol
identification intact while still failing final admission. The pinned public
reader continues to verify the saved JSON file hash and current checkout
before invoking both operations.

One focused pure mutation test covers tool and child provenance, ordered
sources, argv, raw hash, clock/reset and cache-line ports, parameter values,
stale/malformed source, and the protocol/role separation. The existing
native-top admission test remains passing:

```text
python -m pytest -q --tb=short tests/test_p2a_aquila_native_protocol.py tests/test_p2a_aquila_native_top_admission.py
2 passed
```

Python syntax and staged diff checks passed. No HDL tool, simulator or model
ran. No `main.py` or public Wrapper generation route changed. This finite
classification does not infer AXI, Wishbone, cache/device behavior or a
physical RAM count; general P2-A, named AXI Dual and parent M2 remain Open.

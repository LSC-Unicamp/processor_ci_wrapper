# P4-A public SV core write opt-in: first source slice

Based on accepted Wrapper foundation `369c132a8c5aa9b21379644e8904f2169d899143` and the proposed selection contract in `docs/p4a-axi4lite-public-optin-selection-contract-2026-12-12.md`. This slice establishes source-level forwarding only. It does not establish executable adapter behavior, protocol qualification, VHDL true selection, Dual topology, or approved broad public support. P4-A remains open.

## Source boundary

SHA-256 of the foundation inputs: `main.py` `f191fed397ab2dfbc42d2d11f439cd996f4dc772253eb488850bcb69f6153d13`; `core/make_wrapper.py` `f33b60709199e9c34adbdccc642695a6474e025e35114fa0c0ca354e14e2bbbb`; `core/bus_defines.py` `e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5`.

SHA-256 of this source slice: `main.py` `536178ef3c70013b751dba540e76dfdebffa1eac03d8e75a54052fba4b108c1c`; `core/make_wrapper.py` `d2edf981cae52aa1c849aaaa160f1593e0c4f0e8fd61153015f54b6924d9962b`; `core/bus_defines.py` unchanged `e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5`; `tests/test_p4a_axi4lite_public_sv_core_optin.py` `46493a0eb3c3e0aba56bfb76dbbf1a19e70593f4f9fe096765fa9a79e3e9972a`. Selected unchanged dependencies: `core/interface_resolve.py` `ebda66cc1544ce8cba9dc08abc6f11d028147d561e4a109284e2b83f7dc45359`; `internal/axi4lite_to_wishbone.sv` `b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a`; `templates/wrapper_sv.j2` `4313cbbd271491b618e3a62e37f9976835ed99ea4142c192a2475ea49548f9c3`.

## Implemented boundary

`build_wrapper` checks the optional authored Boolean in the selected flat interface immediately after loading the config. SV selects `interface_sv` when present; VHDL selects `interface`. A present field requires complete authored `AXI-Lite` / `Single` metadata. Invalid types, partial metadata, wrong bus or topology, unselected or top-level placement, and overlay or typed routes fail before output-parent creation, input hashing, source preparation, model calls, and staging. A true VHDL value fails at the same boundary. Model-extracted metadata has no authority to select true. The existing strict bus prompt rule remains closed for AXI-Lite.

Only validated true reaches `generate_wrapper`, which checks direct calls and adds `.DECOUPLED_WRITE_OPT_IN (1)` to the single 32-bit SV core instance. Omission and explicit false use the original adapter string and original `generate_wrapper` call shape. The pure public-route fixture pins omitted wrapper SHA-256 `95176702d610aabf1f0c4ee77990bf8dcfeffedbcff13296862791a25f8e575d`; explicit false is byte-identical in that fixture.

## Checks and limits

`python -m pytest -q tests/test_p4a_axi4lite_public_sv_core_optin.py`: 30 passed. `python -m py_compile main.py core/make_wrapper.py core/bus_defines.py tests/test_p4a_axi4lite_public_sv_core_optin.py` and `git diff --check` passed. No Verilator, GHDL, model, or executable behavior run was performed. Further generated-wrapper compilation and adapter behavior evidence is required before broader support can be considered.

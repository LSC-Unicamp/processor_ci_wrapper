# Public strict SV mapping route

The existing `generate_instance(strict_mapping=True)` check rejects a required controller output bound to an unknown bare processor-port identifier before the legacy fallback changes that binding to a default assignment. The ordinary generation route previously never selected it. `build_wrapper(strict_mapping=True)` and `main.py --strict-mapping` now forward that default-off option to the SV instance renderer.

This option applies to the legacy **nonadapter SystemVerilog** generation route, whether its connections are authored or model-extracted. VHDL, pinned overlays, typed binding routes and adapter-based generation reject the option rather than silently ignoring it. The model-free `--validate` CLI also rejects it. The omitted flag keeps the old fallback.

Five new pure public-route tests cover a missing `ghost_o` binding failing before wrapper/simulation or candidate promotion while preserving a known-good output, a valid declared-port binding, omitted-flag compatibility, early VHDL/overlay rejection, adapter rejection before instance generation, and CLI forwarding/inapplicability. `python3 -m unittest discover -s tests -p test_strict_mapping_generation_route.py -q` passed 5 tests; the adjacent strict-bus route and direct renderer modules passed 30 and 8 tests. `py_compile` and diff whitespace checks passed. No model call, simulator build, network call or real-core generation ran.

The guard covers only unknown bare identifiers in the existing required-controller fallback of the nonadapter SV renderer. It does not validate arbitrary expressions, complete port direction/width semantics, AHB/AXI adapters, VHDL mappings or general typed binding. P2-B, M2 and protocol qualification remain open.

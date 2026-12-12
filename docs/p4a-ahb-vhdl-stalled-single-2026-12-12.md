# VHDL AHB SINGLE delayed-ACK boundary

This P4-A check uses `internal/ahblite_to_wishbone.vhd`. The original file SHA-256 was `d0a6461e81c02e5d0256789ad4f95496e22e5fcba58dad5ae424188744917ce0`. The first GHDL 6 VHDL-2008 analysis failed before elaboration: the `not x"00000003"` address-mask expression at line 134 had multiple possible array types. The source now uses `not to_unsigned(3, ADDR_WIDTH)` inside its unsigned address expression, preserving the word-alignment mask with an explicit width. The edited SHA-256 is `12c7ffdd8a122e225d00e0ddf9d0ffd9ff142298768e33b4d1618c9727b14c73`.

The focused command `python3 -m pytest -q tests/test_p4a_ahb_vhdl_stalled_single.py` passed after that correction. Across both attempts there were two analyses (first failed, second passed), one elaboration and two bounded runs. The source pin is verified before and after the successful runs. The test selects `HBURST=000` (source-labeled SINGLE), 32-bit `HSIZE=010`, address `0x1040`, and one read or write. An independent slave would ACK only after two consecutive stable falling-edge WB request samples.

| Run | First WB sample | Next sample | After three further clocks |
| --- | --- | --- | --- |
| Read | Correct address, direction and full-word select | CYC/STB withdrawn; no ACK | No request, ACK or completion |
| Write | Same address/select and data `0xA1B2C3D4` | CYC/STB withdrawn; no ACK | No request, ACK or completion |

The GHDL diagnostic also warned that source-labeled 8/16-beat values truncate in the three-bit counter; those encodings were not selected here. The VHDL SINGLE path fails this independent held-request profile, matching the earlier SV default-path limitation. This check makes no claim about later beats, scripted ACK behavior, AHB protocol support, P4-A closure or CFG-02 parity. The address-mask change fixes analysis only; it does not alter the request-hold state machine.

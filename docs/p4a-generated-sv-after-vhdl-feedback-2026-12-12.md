# Generated SV AXI-Lite requalification after VHDL feedback guard

Foundation `628cddb695553b42624f029f5f4b8173e1b5cad2`. The public VHDL
core feedback guard changed two source hashes used by each generated SV
AXI-Lite fixture. Only their `main.py` pin (SHA-256
`535773c986c42597c776ebd7429098bb7e4ae8dd6261e011d7f8dbc200b4bf05`)
and `core/make_wrapper.py` pin
(`7a420435d491ebb62c9f8c63f89cf5db4a25b3be89a0bf4347df47da24b9d3d4`)
were updated. Adapter, template, and bus-definition pins already matched.
No production source or testbench behavior changed in this requalification.

The core-only smoke, dual-memory smoke, and core-only legacy behavior tests
each ran once, serially. Each created a separate `/tmp` build root and used
one Verilator 5.054 `--binary --timing --Wno-fatal -j 1 -DSIMULATION
--top-module tb` compile with `/usr/bin/time -f %M`, followed by one short
run. Their 12 GiB MemAvailable and 4 GiB `/tmp` free launch gates passed;
the lowest external preflight values were 23,213,644 KiB and 16,075,038,720
bytes respectively.

| Fixture | Focused result | Peak compile RSS | Scratch files | Pytest time | Raw log SHA-256 |
| --- | --- | ---: | ---: | ---: | --- |
| Core-only smoke | Passed | 398,992 KiB | 800,642 bytes | 5.41 s | `3e1e8ff86fdd9bb9338ac7e35aad24714b60a385ebdf345ca918968486c457c1` |
| Dual-memory smoke | Passed | 399,592 KiB | 810,980 bytes | 5.22 s | `3f65d048d54b83a321217c17072986489a15f17b3403945881889c6b9c4e6302` |
| Core-only legacy boundary | Passed negative oracle | 399,688 KiB | 844,741 bytes | 5.17 s | `eef7752100fa4a97d92fd713e92d1cd312cbece026d46eb768abeafa51f52086` |

The legacy fixture still observes AW acceptance at cycle 2, Wishbone launch
at cycle 3 before W acceptance at cycle 8, ACK at cycle 10, and BVALID at
cycle 11. The idle smoke fixtures and this negative boundary requalify only
their pinned generated output. They do not establish broad AXI4-Lite support
or close P2-B/P4-A.

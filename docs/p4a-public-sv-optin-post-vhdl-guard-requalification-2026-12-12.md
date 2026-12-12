# Public SV opt-in checks after the VHDL feedback guard

This bounded requalification starts from Wrapper foundation
`628cddb695553b42624f029f5f4b8173e1b5cad2`. The VHDL feedback guard
changed two pinned production files. The runtime feedback, read-after-write,
and read-first tests now pin `main.py` SHA-256
`535773c986c42597c776ebd7429098bb7e4ae8dd6261e011d7f8dbc200b4bf05`
and `core/make_wrapper.py` SHA-256
`7a420435d491ebb62c9f8c63f89cf5db4a25b3be89a0bf4347df47da24b9d3d4`.
The other three pins in each test were already current. All 15 source-pin
checks and nine pure feedback controls passed before simulator work.

After the other Wrapper SV job released the shared simulator slot, each
focused test ran once, serially, with one Verilator `-j1` compile and one
short run in a separate temporary root. Memory and `/tmp` gates passed
before each launch.

| Test | Result | Launch MemAvailable | `/tmp` free | Compile peak RSS | Scratch | Pytest elapsed |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Runtime feedback | `PUBLIC_SV_OPTIN_RUNTIME_PASS`, AW=2, W=8, WB=9, ACK=13, B=14 | 24,377,656 KiB | 16,068,288,512 B | 401,088 KiB | 865,282 B | 5.56 s |
| Read after write | `PUBLIC_SV_OPTIN_READ_AFTER_WRITE_PASS`, held B/R and two WB ACKs | 24,358,708 KiB | 16,068,288,512 B | 399,544 KiB | 905,030 B | 5.58 s |
| Read first | `PUBLIC_SV_OPTIN_READ_FIRST_PASS`, held R/B and two WB ACKs | 24,383,456 KiB | 16,068,288,512 B | 401,292 KiB | 910,986 B | 5.58 s |

The isolated roots were `p4a-public-sv-optin-7g_t6f6l`,
`p4a-public-sv-readwrite-3jmjeg1e`, and `p4a-public-sv-readfirst-cz_rrkd6`
under `/tmp`; the tests removed them after completion. Only stale test pins
and this checkpoint changed. This requalifies the selected public SV
core-only opt-in sequences. VHDL and dual-memory runtime behavior, broader
protocol and reset behavior, and default selection remain outside this
check. P2-B and P4-A stay **Open**.

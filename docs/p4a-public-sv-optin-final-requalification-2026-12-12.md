# Public SV AXI4-Lite opt-in requalification

This bounded rerun starts from Wrapper foundation
`df5e89b0dfe5cce46fca0937baf18d32a07b5113`. The three existing
public generated SV core-only tests now pin the current `main.py` SHA-256
`ff33a0dc6874017983ca36c899c978987bfd4e4154ad51bd947364ee312d8be5`.
Read-after-write and read-first also update their stale `core/make_wrapper.py`
pin to `60b73c7aef0254479c8f63a497cbdf5aaebd2427982d56c33c4a7feaaaf1dcc0`.
The remaining three source pins in each test were already current and stayed
unchanged. All 15 pinned file checks and nine pure binding controls passed
before simulator work. No production file or testbench behavior changed.

After the other Wrapper SV job released its simulator slot, each focused test
ran exactly once, serially. Each test used a separate temporary root,
Verilator `--binary --timing --Wno-fatal -j 1 -DSIMULATION`, one compile and
one short run. Memory and `/tmp` gates passed before every launch.

| Test | Outcome | Launch MemAvailable | `/tmp` free | Compile peak RSS | Scratch bytes | Pytest elapsed |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Feedback runtime | `PUBLIC_SV_OPTIN_RUNTIME_PASS`, AW=2, W=8, WB=9, ACK=13, B=14 | 24,419,968 KiB | 16,089,546,752 bytes | 399,560 KiB | 865,273 | 5.50 s |
| Read after write | `PUBLIC_SV_OPTIN_READ_AFTER_WRITE_PASS`, two WB requests and ACKs, held B/R | 24,432,752 KiB | 16,089,546,752 bytes | 399,004 KiB | 905,021 | 5.62 s |
| Read first | `PUBLIC_SV_OPTIN_READ_FIRST_PASS`, two WB requests and ACKs, held R/B | 24,452,156 KiB | 16,089,546,752 bytes | 401,772 KiB | 910,977 | 5.56 s |

The temporary roots were respectively `p4a-public-sv-optin-pa9e139n`,
`p4a-public-sv-readwrite-j86zlwee`, and `p4a-public-sv-readfirst-5rbw4dkg`
under `/tmp`; the tests removed them after completion. This requalifies only
the selected public SV core-only opt-in profile and these bounded sequences.
VHDL, dual-memory, masks, errors, wider reset and protocol behavior, and
production selection remain outside this checkpoint. P2-B and P4-A stay
**Open**.

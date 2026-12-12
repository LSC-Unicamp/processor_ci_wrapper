# P4-A public SV core opt-in generated-wrapper runtime check

This is one bounded executable generated-wrapper check based on accepted Wrapper foundation `c662266` and the source-only public route accepted at `dd2a763`. It uses the public `main.build_wrapper` entry point, fixed authored `AXI-Lite` / `Single` metadata with `decoupled_write_opt_in: true`, and authored AXI-Lite connections. Source preparation and built-in simulation are patched; no model is called and no real-core signature is claimed. The rendered sole 32-bit core adapter is asserted to contain exactly one `.DECOUPLED_WRITE_OPT_IN (1)`.

## Exact source pins

| File | SHA-256 |
| --- | --- |
| `main.py` | `80059df99177de37dd865ebc52c6c51a1104765039ed4e4843694ac9407c2975` |
| `core/make_wrapper.py` | `d2edf981cae52aa1c849aaaa160f1593e0c4f0e8fd61153015f54b6924d9962b` |
| `core/bus_defines.py` | `e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5` |
| `templates/wrapper_sv.j2` | `4313cbbd271491b618e3a62e37f9976835ed99ea4142c192a2475ea49548f9c3` |
| `internal/axi4lite_to_wishbone.sv` | `b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a` |

## Bounded behavior and result

The synthetic processor offers AW at cycle 1 and W at cycle 7, holds BREADY low until cycle 21, and issues no reads. An independent WB sink samples the write and delays a single ACK for at least five falling-edge samples. The bench checks that no WB request appears before both AW and W acceptance, that exactly one stable captured WB write has address `0x00001040`, data `0xA1B2C3D4`, and strobe `0xD`, and that one B response remains asserted while BREADY is low before one consumption. It counts AW, W, WB request, ACK, and B events and watches six further cycles for duplicates.

Immediately before the one compile, `/proc/meminfo` showed `MemAvailable: 26429444 kB` and `/tmp` had `16152739840` free bytes, above the 12 GiB and 4 GiB gates. The isolated `/tmp` Verilator `-j1` compile completed within the 90-second cap. Peak compile process RSS was `399104 KiB`; measured scratch files occupied `864600` bytes. The one short run exited 1 at simulation time `87000` with the exact first failure:

```
[87000] %Fatal: tb.sv:48: Assertion failed in tb: WB request changed before ACK
%Error: /tmp/p4a-public-sv-optin-2ht2ic7b/tb.sv:48: Verilog $stop
Aborting...
```

The failure was in the observer: the independent sink marked the request active on a falling edge before the rising-edge observer had captured `held_request`, so the observer compared the request against an uninitialized value. The observer was corrected to capture the first rising-edge WB request and count subsequent request episodes. There was no second compile or run, so executable opt-in behavior remains unverified by this check. The exact failed result is retained here; no production file was changed.

Scope is one generated SV core-only opt-in profile. VHDL and Dual, other masks, errors, reset, broader protocol, P2-B, and P4-A remain open.

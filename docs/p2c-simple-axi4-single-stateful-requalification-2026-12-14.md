# Simple one-beat AXI4 Single stateful route requalification

Foundation: Wrapper `9760eca`; isolated branch `work/simple-axi4-stateful-single-20261214`. This replaces only the two selected synthetic Processor programs and their validation sinks for the existing SV/VHDL Single routes. The public selection remains `bus_type=AXI`, `memory_interface=Single`, `accepted_handshake_opt_in=true`, `axi4_capability_profile=simple32-id4-onebeat-okay-v1` with the same 21 direct `AXI_*` connections. The generated candidate bytes retain their prior hashes; the selected source bytes and staged sink bytes change. This profile is one 32-bit, four-bit-ID, one-beat, OKAY-response subset, not full AXI4.

Both programs now issue one masked write at byte address `0x1040`, wait for the accepted B response, then issue one read from **the same address**. The SV program writes `A1B2C3D4` with strobe `D` to initially stored `11223344`; its independent four-byte backing must become `A1B233D4`. The VHDL program writes `12345678` with strobe `E` to the same initial word; its backing must become `12345644`. Each sink derives read data from its byte array at the requested byte address after the delayed write ACK. The selected Processor checks the returned read value and four-bit IDs. The sinks independently check request fields, delayed ACKs, response IDs and held B/R responses, accepted-event order and counts, final memory state, and absence of duplicate traffic in their bounded window.

| Language | Selected source SHA-256 | Generated candidate SHA-256 | Independent sink SHA-256 |
| --- | --- | --- | --- |
| SV | `3dd2ee076b57851b3a9d953cad086d22f5fbc275879f8b01c02eeb62dc68b186` | `c642710b30227bfeb691f542cd7cc04e8b7aa10d8434015f9c8d6e78e14377ee` | `ab54323eb9c4124758dad4360f5a15b8ae26278ad05032487cdb51cd242c5660` |
| VHDL | `d816c5fcb218bc59791401bcf4b2ac9c2b259993848635ebb301fb7a35ef1489` | `21f09a84a2e07b0390486bcfd4b13b4e258f9f9f9457bba59e1a0abeddddee83` | `f7029fd4226251995219e52c7a5d5c1991c27ef14b303193de2ed54c6e4a41c8` |

Source-only checks at this foundation: focused P2-A selected observation `4/4` pass; selected feedback/binding preflight `2/2` pass; simple AXI4 P2-B named binding `12/12` pass; staged drift/public-dispatch controls `6/6` pass. Python syntax and `git diff --check` pass. The selected top still has the exact observed 23 ports, and both rendered candidates have the same prior bytes. These checks use real selected-top observation and rendering, with the validation step mocked only in the pure preflight tests.

The public P2-C repeat ran two serial real `main.build_wrapper` promotions per language in separate roots with `require_selected_p2b_binding=True` and `selected_adapter_validate=True`. Each job admitted the exact staged source/candidate/sink/adapter/tool pins, obtained the independent executable verdict, and promoted the same candidate hash shown above. Changing only the selected read address to `0x1044` then caused `input drift` before replacement and preserved the first wrapper byte-for-byte. No `.wrapper-candidate-*` sibling remained. The selected public branch does not use signature smoke.

Before HDL, preflight found 15,930,953,728 bytes `MemAvailable` and 5,589,946,368 bytes free under `/tmp`, exceeding the required 12 GiB/4 GiB gates. The focused commands, all with `MAKEFLAGS=-j1`, were:

```text
python -m pytest -q tests/test_p4a_simple_sv_public_accepted.py::test_public_generated_simple_axi_once --basetemp=/tmp/simple-axi-stateful-feature-sv-20261214
python -m pytest -q tests/test_p4a_simple_vhdl_public_accepted.py::test_public_vhdl_accepted_handshake_once --basetemp=/tmp/simple-axi-stateful-feature-vhdl-20261214
python -m pytest -q tests/test_p2c_simple_axi4_single_public_promotion.py --basetemp=/tmp/simple-axi-stateful-p2c-repeat-20261214
```

The SV public feature check passed `1/1` in 5.17 s; its compiled job used `-j 1` and peak compile RSS 398,840 KiB. The independent oracle reported `memory=a1b233d4 read=a1b233d4 bid=5 rid=3`, one accepted AW/W/AR/B/R and two delayed WB requests/ACKs, with B/R held for 10/9 sampled cycles. The VHDL public feature check passed `1/1` in 0.31 s; GHDL reported `requests=2 acks=2 memory=12345644 read=12345644 bid=5 rid=3` at 280 ns. Its analyze/elaborate/run stages all returned zero. The public P2-C repeat passed `2/2` cases in 11.16 s, containing two real promoted jobs per language and the read-address drift negative control. The exact direct feature receipts are retained under the two feature test roots; the four public promoted wrappers and hashes remain under the repeat root.

This changes the exact P2 route source identity and requalifies P2-A selected observation, P2-B named binding and P2-C repeat for the new source. Earlier distinct-address P2-C and P4-A/B documents remain historical receipts for their older source bytes. The four-byte sink is an explicit **harness** backing at `0x1040`; it does not prove CPU physical RAM, a second memory, system endian, wider width, burst/LAST, error response, arbitrary ID, reset phase, or a complete mask/stall range. P4-A and P4-B remain open beyond this finite transaction.

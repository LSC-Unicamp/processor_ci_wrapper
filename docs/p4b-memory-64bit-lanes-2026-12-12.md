# P4-B 64-bit memory lane width/mask/address check — 2026-12-12

This is one bounded width/lane check for the frozen responder `internal/memory.sv` at accepted base `11cfc5223eac1034d3ca952dca4d3df11cd54b97`. The tested source SHA-256 is `efaef60fbe06a7ebc9cb642fa9b5442d8cd83943fd27add9dbc091d709d19a5a`, pinned and asserted by `tests/test_memory_64bit_lanes.py` before compiling; the test refuses to run if the source drifted. No production file was edited.

## Bench

One synthetic single-instance SystemVerilog bench around `internal/memory.sv` with `DATA_WIDTH=64`, `ACK_DELAY_CYCLES=2`, `STRICT_ADDRESS_CHECKS=1`, Verilator 5.054. Five classic non-pipelined held requests, all against one selected 64-bit beat at byte address `0x40` (8-byte aligned, word aligned, in range). Each request is driven at a negedge, held stable through its ACK edge, deasserted, and followed by one idle negedge. Op i is first sampled at edge 4i+2 and ACKed exactly at edge 4i+4. Memory starts without an initialized image, so the first full write determines every byte:

| Op | Request | Effect / pre-edge readback at ACK |
| --- | --- | --- |
| 0 | W sel=`FF` `0x1111111122222222` at `0x40` | low word `0x22222222` from `data[31:0]`, high word `0x11111111` from `data[63:32]` |
| 1 | R sel=`FF` | `0x1111111122222222` — proves low/high 32-bit word order; a swapped bridge would read `0x2222222211111111` |
| 2 | W sel=`02` `0x000000000000AA00` | low-half byte 1 ← `0xAA` |
| 3 | W sel=`20` `0x0000A50000000000` | beat byte 5 (high word byte 1) ← `0xA5` |
| 4 | R sel=`FF` | `0x1111A5112222AA22` — byte selects across both halves in one readback |

## Frozen positive oracle

The oracle fixes five ordered ACK events with fields `(cycle, we, sel, addr, wdata, rdata)` at ACK edges exactly 4, 8, 12, 16, 20 (first-sample edge + `ACK_DELAY_CYCLES`). A per-edge log samples `ack` at every posedge: the test asserts ACK=1 at exactly those five edges and at no other sampled edge of the run — one ACK per request, no early ACK one cycle after first sample, no leaked ACK. The final readback `0x1111A5112222AA22` (low word `0x2222AA22`, high word `0x1111A511`) fixes both lane byte-select positions and the word order.

## Mutant run (same oracle)

`+mutated_payload` changes only op 3's payload byte 5, `0xA5` → `0xA6` (`0x0000A60000000000`); timing, sel and address are unchanged. The same positive oracle shows its first discrepancy at event index 3, field `wdata` (expected `0x0000A50000000000`, actual `0x0000A60000000000`); ACK edges and the ACK pattern are unchanged. The following readback (event index 4) returns `0x1111A6112222AA22`, whose differing-byte set against the frozen readback is exactly byte 5, identifying the changed bytes. Events 0–2 still match the oracle exactly.

## 8-byte alignment statement

8-byte alignment is unproven by this test. The bench only drives the 8-byte-aligned address `0x40`, and the responder's `STRICT_ADDRESS_CHECKS=1` path enforces only word alignment (`addr_i[1:0] == 2'b00`) plus whole-beat range; this test neither exercises nor establishes beat (8-byte) alignment enforcement. No 64-to-32 core bridge or real-core memory topology is inferred.

## Commands and results

The test performs exactly one Verilator compile and exactly two short simulations per run (positive, then `+mutated_payload`), reusing the one compiled executable. Temporary bench/object directory per run (fresh suffix), compile timeout 120 s, run timeout 120 s. The exact effective argument vectors were:

```text
['verilator', '--cc', '--exe', '--build', '--timing', '--main', '-Wno-fatal', '-Wno-DECLFILENAME', '--top-module', 'tb', '--Mdir', '<tmp>/memory-64bit-lanes-<suffix>/obj_dir', 'tb.sv', 'memory.sv', '-CFLAGS', '-std=c++17']
['<tmp>/memory-64bit-lanes-<suffix>/obj_dir/Vtb']
['<tmp>/memory-64bit-lanes-<suffix>/obj_dir/Vtb', '+mutated_payload']
```

Focused validation (repo root):

```text
python3 -m unittest discover -s tests -p test_memory_64bit_lanes.py -v   -> Ran 3 tests ... OK
python3 -m py_compile tests/test_memory_64bit_lanes.py                   -> OK
git diff --check                                                         -> clean
git diff --no-index --check /dev/null tests/test_memory_64bit_lanes.py   -> no whitespace errors
```

Verification history: an earlier run of the same bench failed two assertions because the frozen oracle in the test contained a hex-literal arithmetic error (the readback constants had low/high words transcribed wrongly). The DUT trace was self-consistent and matched the corrected constants exactly, so only the test's expected values were fixed; production was not rewritten. The recorded run above is the final state and passed all three tests (normal oracle match, mutant divergence with byte-position identification, parser rejection of malformed/missing ACK lines).

## Limits

Trace-level evidence only for the synthetic frozen responder: no RISC-V ISA, real-core, protocol-wide, directed-promotion, M1/M2 or P4-B closure, CFG-02, new frozen-gate, or signature claim is made, and no 64-to-32 bridge or memory-topology conclusion is drawn.

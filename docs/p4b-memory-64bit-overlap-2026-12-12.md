# P4-B 64-bit strict memory alignment finite runtime check — 2026-12-12

Bounded runtime check of the Option A decision (word-aligned sliding 64-bit
windows) recorded in `docs/p4b-memory-64bit-alignment-boundary-2026-12-12.md`
(commit `c97030d`). It qualifies, at trace level, what the source-only audit
`1466223` derived for `DATA_WIDTH=64` with `STRICT_ADDRESS_CHECKS=1`: a 64-bit
beat at byte address `0x40` touches backing words 16/17 and a beat at `0x44`
touches words 17/18, overlapping in word 17, and `0x42` is fatal. The accepted
runtime evidence `0262c13` (`docs/p4b-memory-64bit-lanes-2026-12-12.md`,
`tests/test_memory_64bit_lanes.py`) proved only one `0x40` beat; this check
adds the `0x44` sliding-window overlap and the strict-alignment negative
control on the same frozen source.

## Pins

| Item | Value |
| --- | --- |
| Worktree | `wrapper-p4b-64bit-overlap` (isolated child; only the two files named below added) |
| HEAD | `c97030d54e30b61e2631a1b886e50247fcbe3fc1` (`c97030d`, "Record sliding 64-bit alignment policy") |
| `internal/memory.sv` SHA-256 | `efaef60fbe06a7ebc9cb642fa9b5442d8cd83943fd27add9dbc091d709d19a5a` |
| Files owned by this task | `tests/test_memory_64bit_overlap.py`, `docs/p4b-memory-64bit-overlap-2026-12-12.md` (both new; left uncommitted) |
| Related commits | `1466223` (source-only alignment audit), `0262c13` (accepted 0x40 lane runtime), `c97030d` (Option A decision) |

The test pins the SHA-256 and refuses to compile if `internal/memory.sv`
drifted (`tests/test_memory_64bit_overlap.py`, `MEMORY_SHA256`); the pin was
also verified before and after the run with `sha256sum`. No production file,
existing test, existing doc, checklist, ledger, or config was edited; no RTL
was changed.

## Bench

One synthetic independent single-instance testbench around `internal/memory.sv`
with `DATA_WIDTH=64`, `ACK_DELAY_CYCLES=2`, `STRICT_ADDRESS_CHECKS=1`, default
`MEMORY_SIZE=4096` (1024 x 32-bit backing words), Verilator 5.054, no
initialized memory image. Classic non-pipelined held-request cadence, identical
to the accepted lanes bench: each request is driven at a negedge, held stable
(`cyc/stb/we/sel/addr/data`) through its ACK edge, deasserted at the following
negedge, followed by one idle negedge. Operation i is first sampled at edge
4i+2 and ACKed exactly at edge 4i+4 (ACK edge = first-sample edge +
`ACK_DELAY_CYCLES`). A per-edge log samples `ack` at every posedge.

Exactly one Verilator compile and exactly two short simulator runs were
performed in total, reusing the one compiled executable:

1. Positive run (no plusargs): the four-operation oracle below.
2. Negative run (`+negative_align`): the strict-alignment control below.

## Positive run: frozen four-operation sliding-window oracle

All operations `sel=FF`; operations 2-3 drive `wdata=0` (read).

| Op | Request | Effect / pre-edge readback at ACK |
| --- | --- | --- |
| 0 | W@`0x40` data `0x1111111122222222` | backing word 16 <- `0x22222222` (`data[31:0]`), word 17 <- `0x11111111` (`data[63:32]`) |
| 1 | W@`0x44` data `0xAAAAAAAABBBBBBBB` | word 17 <- `0xBBBBBBBB`, word 18 <- `0xAAAAAAAA` (overwrites the shared word 17) |
| 2 | R@`0x40` | `0xBBBBBBBB22222222` — word 16 intact as low word, overwritten word 17 as high word |
| 3 | R@`0x44` | `0xAAAAAAAABBBBBBBB` — word 17 as low word, word 18 as high word |

Frozen oracle events `(cycle, we, sel, addr, wdata, rdata)` at ACK edges
exactly 4, 8, 12, 16:

```text
(4,  1, 0xFF, 0x40, 0x1111111122222222, 0x0000000000000000)
(8,  1, 0xFF, 0x44, 0xAAAAAAAABBBBBBBB, 0x0000000000000000)
(12, 0, 0xFF, 0x40, 0x0000000000000000, 0xBBBBBBBB22222222)
(16, 0, 0xFF, 0x44, 0x0000000000000000, 0xAAAAAAAABBBBBBBB)
```

Result: PASS. The run produced exactly these four ordered ACK events; across
every sampled edge of the run, ACK=1 at exactly edges 4, 8, 12, 16 and at no
other sampled edge — one ACK per held request at the expected delayed
completion edge, no early ACK one cycle after first sample, no leaked or
unsolicited ACK. A per-test arithmetic model of the frozen source's word
indexing (`_beat_words`/`_apply_full_write`/`_read_beat`) independently derives
`0x40 -> {16, 17}`, `0x44 -> {17, 18}`, shared word `{17}`, and the two
readbacks above, and agrees with the oracle fields exactly.

## Negative run: strict alignment control at 0x42

`+negative_align` drives one held W@`0x42` (`sel=FF`, poison payload
`0xDEADBEEFDEADBEEF`) and then idles for six negedges. Under the frozen
source the strict check block fatals on any posedge with `cyc_i && stb_i` and
a non-word-aligned address; the earliest possible ACK edge for a request first
sampled at edge 2 is edge 4, and a write commits only at a completion edge, so
the fatal necessarily precedes any ACK or write.

Captured negative-run output (stdout; returncode 1, stderr empty):

```text
EDGE:1,0
[15] %Fatal: memory.sv:48: Assertion failed in tb.dut.gen_address_checks: Memory: misaligned byte address 0x00000042
%Error: memory.sv:48: Verilog $stop
Aborting...
```

Result: PASS. The test asserts all of:

- simulation exit status nonzero (the run did not complete normally);
- the explicit DUT diagnostic `Memory: misaligned byte address 0x00000042`
  appears in stdout+stderr (Verilator wraps it in its `%Fatal` line; the test
  matches the raw diagnostic substring, not the wrapper);
- no `ACK_EVENT` line and no per-edge sample with ACK=1 (no ACK was observed
  before the fatal);
- every sampled edge is at most edge 2 (death at or before the first sample
  edge, strictly before the earliest possible ACK at edge 4 and before any
  write commit);
- no `SIM_DONE` (never silently completed), no `WATCHDOG_TIMEOUT` (not a
  timeout), and no `NEGATIVE_NOT_FATAL` bench sentinel — the bench emits that
  sentinel and fails if the DUT accepts the misaligned request instead, so a
  silently accepted write cannot pass this test.

The misaligned access is therefore rejected by an explicit fatal diagnostic
before any ACK or write, not silently accepted.

## What the overlap is, and is not

The demonstrated overlap is source-visible backing-store overlap only: two
sliding word-aligned 64-bit windows (`0x40`, `0x44`) share backing word 17 in
the synthetic 32-bit word array, so a full-sel write at `0x44` overwrites the
bytes a `0x40` read returns on its upper half. This is exactly the Option A
behavior the source implements (word alignment `addr_i[1:0] == 2'b00` plus
whole-beat range; no bit-2 check).

It is not a claim about:

- physical memory topology or real memory geometry (the backing store is a
  synthetic word array);
- system endianness or which physical byte addresses the two bus words carry
  (no 64-to-32 core bridge exists or is inferred; `internal/memory.sv` defines
  bus-side lane order only);
- cache behavior, arbitration, or any protocol-level contract beyond the
  frozen responder's held-request interface.

## Commands and results

Run at repo root in the isolated worktree. Effective simulator argument
vectors (one compile, two runs; temp bench/object dir per run, compile timeout
120 s, run timeout 120 s):

```text
['verilator', '--cc', '--exe', '--build', '--timing', '--main', '-Wno-fatal', '-Wno-DECLFILENAME', '--top-module', 'tb', '--Mdir', '<tmp>/memory-64bit-overlap-<suffix>/obj_dir', 'tb.sv', 'memory.sv', '-CFLAGS', '-std=c++17']
['<tmp>/memory-64bit-overlap-<suffix>/obj_dir/Vtb']
['<tmp>/memory-64bit-overlap-<suffix>/obj_dir/Vtb', '+negative_align']
```

Focused validation (repo root):

```text
sha256sum internal/memory.sv                -> efaef60fbe06a7ebc9cb642fa9b5442d8cd83943fd27add9dbc091d709d19a5a (before and after the run)
MEMORY_64BIT_OVERLAP_DUMP_OUTPUT=1 python3 -m unittest discover -s tests -p test_memory_64bit_overlap.py -v
                                            -> Ran 4 tests in 4.146s ... OK
python3 -m py_compile tests/test_memory_64bit_overlap.py
                                            -> OK
git diff --check                            -> clean
git diff --no-index --check /dev/null tests/test_memory_64bit_overlap.py
                                            -> no whitespace errors
git diff --no-index --check /dev/null docs/p4b-memory-64bit-overlap-2026-12-12.md
                                            -> no whitespace errors
git status --short                          -> only the two new files (untracked, uncommitted)
```

The four tests: positive oracle match (four ordered ACK edges, exact fields,
per-edge ACK pattern); overlap word-index derivation (pure arithmetic, no
simulator); negative-run fatal contract (diagnostic, no ACK, no silent
acceptance); parser rejection of malformed/missing ACK lines. The env var
`MEMORY_64BIT_OVERLAP_DUMP_OUTPUT` only prints the raw negative-run output
captured above; it does not change any assertion. No actual result differed
from the oracle; no mismatch to report.

## Limits / non-claims

Trace-level evidence only for the synthetic frozen responder
`internal/memory.sv` at the pinned SHA-256, `DATA_WIDTH=64`,
`ACK_DELAY_CYCLES=2`, `STRICT_ADDRESS_CHECKS=1`, default `MEMORY_SIZE=4096`:
no RISC-V ISA, real-core, memory-topology, 64-to-32 core-bridge,
protocol-wide, directed-promotion claim is made; no M1/M2/P4-B closure, no
CFG-02 closure, no new frozen gate, no signature, and no production change.
Non-default capacities, other `DATA_WIDTH`/delay profiles, and the
`ACK_DELAY_SEED` path are not exercised by this check. The two new files are
left uncommitted, as dispatched.

# P4-B/P1-B 64-bit address/alignment boundary classification — 2026-12-12

Source-only classification of what `DATA_WIDTH=64` with `STRICT_ADDRESS_CHECKS=1`
does at byte address `0x40` versus `0x44` in the frozen responder
`internal/memory.sv`, compared against the accepted 64-bit lane runtime evidence
`docs/p4b-memory-64bit-lanes-2026-12-12.md` (commit `0262c13`).

This document is a deduction from pinned source. It runs no simulator, compiler,
network access, or tests. It claims no new runtime observation and no defect.
The alignment choice was open when the audit was written; the coordinator's
subsequent Option A decision below preserves the existing sliding-window behavior
pending a bounded runtime check.

## Pins

| Item | Value |
| --- | --- |
| Worktree | `wrapper-p4b-64bit-align-boundary` (isolated; only this document added) |
| HEAD | `cf7f388366afb0110eed91848f2ccef12d876711` (`cf7f388`, "Record AXI4-Lite boundary in frozen checks") |
| `internal/memory.sv` SHA-256 | `efaef60fbe06a7ebc9cb642fa9b5442d8cd83943fd27add9dbc091d709d19a5a` |
| Evidence commit | `0262c13` ("Test 64-bit delayed memory byte lanes"), ancestor of HEAD; adds `docs/p4b-memory-64bit-lanes-2026-12-12.md` and `tests/test_memory_64bit_lanes.py` |
| Evidence accepted base | `11cfc5223eac1034d3ca952dca4d3df11cd54b97` (per evidence doc line 3) |

`internal/memory.sv` is byte-identical (same SHA-256) at `11cfc52`, `0262c13`, and
HEAD; `git diff cf7f388 0262c13 -- internal/memory.sv` is empty. The frozen lane
test pins the same SHA-256 before compiling
(`tests/test_memory_64bit_lanes.py` line 56), so this document's source and the
accepted runtime evidence describe the same bytes.

## Scope and method

- Read `internal/memory.sv` (180 lines) and the accepted evidence document/test;
  classify the strict address predicate and the 32-bit backing-store indexing in
  both the zero-delay and delayed responder paths.
- Concrete instance for classification: `DATA_WIDTH=64`,
  `STRICT_ADDRESS_CHECKS=1`, default `MEMORY_SIZE=4096` (the frozen bench
  overrides only `DATA_WIDTH`, `ACK_DELAY_CYCLES`, `STRICT_ADDRESS_CHECKS`;
  `tests/test_memory_64bit_lanes.py` lines 77-78), so `BEAT_BYTES=8`,
  `CAPACITY_BYTES=4096`, `BIT_INDEX=11`, backing store = 1024 x 32-bit words.
- No simulator, compile, network, or broad tests were run for this document
  (the disjoint AXI4-Lite lane owns the simulator); no production file, test,
  checklist, or ledger was edited; nothing was committed.

## Source facts (line citations into `internal/memory.sv`)

- Parameters: `MEMORY_SIZE = 4096` (line 3), `DATA_WIDTH = 32` (line 4),
  `ACK_DELAY_CYCLES = 0` (line 10), `STRICT_ADDRESS_CHECKS = 1'b0` (line 11).
  `sel_i` is one bit per beat byte: `[DATA_WIDTH/8-1:0]` (line 20). `addr_i` is
  the full 32-bit byte address (line 22).
- Backing store (line 30): `logic [31:0] memory [(MEMORY_SIZE/4)-1:0];` — always
  32-bit words, regardless of `DATA_WIDTH`. For `DATA_WIDTH=64` one beat spans
  two consecutive backing words.
- `BIT_INDEX = $clog2(MEMORY_SIZE) - 1` (line 29); the word index used for
  slicing is `addr_i[BIT_INDEX:2]`, i.e. the byte address shifted right by 2,
  truncated to the capacity word range (line 72, 84, 145, 168). The low two
  address bits are discarded by the slice; under strict checks they are
  guaranteed zero first.
- Strict predicate (lines 33-53, `gen_address_checks`):
  - `word_aligned = addr_i[1:0] == 2'b00` (line 41) — 4-byte word alignment
    only. There is no check of `addr_i[2]` (or any bit above bit 1) anywhere in
    the module (verified by grep).
  - `beat_in_range = {1'b0, addr_i} + BEAT_BYTES <= CAPACITY_BYTES` (line 42) —
    byte-granular whole-beat range check, zero-extended to 33 bits so addresses
    near 2^32 cannot wrap; disabled byte lanes do not shrink the checked range
    (comment lines 34-35: "Check the whole bus beat, including disabled byte
    lanes, before truncating the byte address").
  - `request_active = cyc_i && stb_i && word_aligned && beat_in_range`
    (line 43). Both responder paths consume this single signal, so the address
    policy is path-independent.
  - Fatal checks (lines 45-53) fire on any posedge with `cyc_i && stb_i`:
    misaligned address first (`$fatal(1, "Memory: misaligned byte address
    0x%08h")`, lines 47-48), else out-of-range (`$fatal(1, "Memory:
    out-of-range %0d-byte access ...")`, lines 49-51). A misaligned and
    out-of-range address therefore reports misaligned first.
- Legacy path (`STRICT_ADDRESS_CHECKS=0`, lines 54-56): `request_active =
  cyc_i && stb_i`; no alignment or range check.
- Zero-delay path (`ACK_DELAY_CYCLES == 0`, lines 65-89): read drives
  `data_o[lane*32 +: 32]` from `memory[(addr_i[BIT_INDEX:2] + lane) %
  (MEMORY_SIZE/4)]` combinationally (lines 70-73); `ack_o = request_active`
  (line 76); byte-masked write commits at the posedge (lines 79-89).
- Delayed path (`ACK_DELAY_CYCLES > 0`, lines 90-174): the first sampled request
  is captured (`we_q`, `addr_q`, `sel_q`, `data_q`, lines 154-162); read data is
  driven from the captured address while pending, same two-word expression
  (lines 166-169); the byte-masked write commits exactly once at the completion
  edge from the captured fields (lines 141-149); `ack_o` is high only in the
  cycle before the completion edge (line 174). A withdrawn request is canceled
  without write or ACK (lines 134-137).
- Byte-select indexing (line 83-85 zero-delay, line 144-146 delayed):
  `sel_i[lane*4 + byte_index]` (resp. `sel_q`) gates one byte of backing word
  `(w + lane)` at `byte_index*8`, paired positionally with
  `data_i[lane*32 + byte_index*8 +: 8]` (resp. `data_q`). Any subset of `sel`
  bits is accepted; there is no contiguity, endianness, or lane-swap
  interpretation inside the module.

## Classification: `DATA_WIDTH=64`, `STRICT_ADDRESS_CHECKS=1`, `MEMORY_SIZE=4096`

Word index `w = addr_i[11:2]`; backing word `k` covers byte addresses `4k` to
`4k+3`.

| | byte address `0x40` | byte address `0x44` |
| --- | --- | --- |
| `addr_i[1:0]` | `2'b00` -> `word_aligned = 1` | `2'b00` -> `word_aligned = 1` |
| 8-byte aligned? | yes (`0x40 mod 8 = 0`) | no (`0x44 mod 8 = 4`); nothing checks bit 2 |
| `beat_in_range` | `0x40 + 8 = 0x48 <= 0x1000` -> 1 | `0x44 + 8 = 0x4C <= 0x1000` -> 1 |
| `request_active` | `cyc_i && stb_i` (accepted, no fatal) | `cyc_i && stb_i` (accepted, no fatal) |
| word index `w` | `0x40[11:2] = 16` | `0x44[11:2] = 17` |
| backing words touched | `memory[16]`, `memory[17]` | `memory[17]`, `memory[18]` |
| byte span of the beat | `0x40`-`0x47` | `0x44`-`0x4B` |

Read mapping (identical expression in both paths, lines 71-72 and 167-168):

- `data_o[31:0]`  <- `memory[w]`     (`0x40`: word 16; `0x44`: word 17)
- `data_o[63:32]` <- `memory[w + 1]` (`0x40`: word 17; `0x44`: word 18)

Write mapping (lines 79-89 zero-delay; lines 141-149 delayed, from captured
`addr_q`/`sel_q`/`data_q`): for `lane` in {0, 1} and `byte_index` in {0..3},
`sel_i[lane*4 + byte_index]` gates one byte:

- `sel_i[3:0]`  gates bytes of `memory[w]`     (`0x40`: word 16 = bytes `0x40`-`0x43`), fed from `data_i[31:0]`
- `sel_i[7:4]`  gates bytes of `memory[w + 1]` (`0x40`: word 17 = bytes `0x44`-`0x47`), fed from `data_i[63:32]`

Within each 32-bit word, `byte_index` counts bytes of that word; the pairing is
purely positional (bus byte `lane*32 + byte_index*8` -> word `w+lane`, byte
`byte_index`). The module fixes bus-side lane order only; it does not define how
the two words map onto system-physical byte addresses of a beat (see Unsupported
below).

**Overlap.** The `0x44` beat overlaps the `0x40` beat in backing word
`memory[17]` (bytes `0x44`-`0x47`): it is the high word (`data_o[63:32]`) of the
`0x40` beat and the low word (`data_o[31:0]`) of the `0x44` beat. A full-sel
64-bit write at `0x44` overwrites exactly the bytes that a `0x40` read returns on
its upper half. This sliding-window behavior is accepted by the source: no fatal,
no gating, identical in both paths, because the predicate tests only
`addr_i[1:0]` and the whole-beat range.

**Range check.** Byte-granular and beat-sized: `addr + 8 <= 4096`, independent of
`sel_i`. For `MEMORY_SIZE=4096` the last legal 64-bit base is `0xFF8`
(`0xFF8 + 8 = 0x1000 <= 0x1000`, word index `1022 + 1 = 1023`); `0xFFC` is fatal
with "out-of-range 8-byte access at 0x00000ffc (capacity 4096 bytes)". Both
`0x40` and `0x44` pass with large margin. The 33-bit zero-extended addition
(line 42) prevents wrap for addresses near 2^32.

**Word-index modulo.** The slice expression carries `% (MEMORY_SIZE/4)` (lines
72, 84, 145, 168). Under strict checks this modulo can never wrap: in-range 64-bit
bases satisfy `w <= (4096-8)/4 = 1022`, so `w + 1 <= 1023 = MEMORY_SIZE/4 - 1`.
The modulo is load-bearing only in the legacy path, where it aliases
out-of-capacity word indices (e.g. legacy `STRICT_ADDRESS_CHECKS=0` at `0xFFC`
would read/write word `1023` then wrap to word `0`).

**Byte select meaning.** `sel_i` is a per-beat-byte mask with lane-local byte
positions: `sel_i[lane*4 + byte_index]` selects byte `byte_index` of backing word
`w + lane`, positionally paired with the same-position byte of `data_i`'s
corresponding 32-bit half. There is no endianness transform, lane rotation, or
density requirement; `sel = 8'h00` is a legal (no-op) write and any sparse subset
is accepted by construction.

**8-byte alignment: not enforced.** The only alignment predicate in the module is
`addr_i[1:0] == 2'b00` (line 41); no `addr_i[2]` check exists. Therefore, for
`DATA_WIDTH=64` with `STRICT_ADDRESS_CHECKS=1`, the implemented policy is
"word-aligned (4-byte) base address plus whole-beat byte range", and 4-byte-spaced
64-bit windows at `0x40` and `0x44` are both accepted, with the overlap above.
A 4-byte-misaligned address (e.g. `0x42`) is fatal ("misaligned byte address")
before any range consideration (lines 47-51).

**Zero-delay vs delayed equivalence.** Both paths use the same backing-store
expression `memory[(addr[BIT_INDEX:2] + lane) % (MEMORY_SIZE/4)]` with the same
two-lane split, and both are gated by the same strict `request_active`
(line 43; consumed at lines 71, 80, 154). The delayed path only substitutes the
captured address `addr_q` (captured at the first sample edge, lines 154-162) for
the live `addr_i`, and commits the write once at the completion edge (lines
141-149). Consequently the address/alignment classification above is identical
for `ACK_DELAY_CYCLES=0` and `ACK_DELAY_CYCLES>0`; `ACK_DELAY_CYCLES` changes
when the request completes, not which bytes it touches. The fatal-check block
(lines 45-53) is path-independent: it fires on any posedge where `cyc_i &&
stb_i` presents an illegal address.

## Comparison with the accepted 0x40 runtime evidence

The accepted evidence (`docs/p4b-memory-64bit-lanes-2026-12-12.md`, commit
`0262c13`, from `tests/test_memory_64bit_lanes.py`) ran one synthetic
single-instance bench with `DATA_WIDTH=64`, `ACK_DELAY_CYCLES=2`,
`STRICT_ADDRESS_CHECKS=1` (evidence doc line 7), five held requests all at byte
address `0x40` (test line 113), and froze the oracle (test lines 147-153):
write `sel=FF 0x1111111122222222` then full readback `0x1111111122222222`
(low word `0x22222222` from `data[31:0]`, high word `0x11111111` from
`data[63:32]`), byte writes `sel=0x02` (low-word byte 1 = `0xAA`) and
`sel=0x20` (high-word byte 1 = `0xA5`), final readback
`0x1111A5112222AA22`, with ACK exactly at edges 4, 8, 12, 16, 20.

Consistency with this source deduction:

- The runtime-observed lane order (low word from `data[31:0]`, high word from
  `data[63:32]`; word order fixed by the readback) is exactly the two-word slice
  derived from lines 71-72 / 167-168 and 83-85 / 144-146. The evidence therefore
  independently confirms the delayed-path derivation at `0x40`.
- The evidence doc itself already states (lines 25-27) that 8-byte alignment is
  unproven by that test and that the strict path enforces only word alignment
  (`addr_i[1:0] == 2'b00`) plus whole-beat range. This document extends that
  statement by deduction to `0x44`: it is accepted, yields words 17/18, and
  overlaps word 17 with the `0x40` beat.

Explicit limits of this comparison:

- The `0x44` behavior above is a **source deduction only**. No simulator was run
  for this document; no new runtime observation is claimed, and the accepted
  evidence observes only `0x40`.
- **No defect is claimed.** Accepting `0x44` is consistent with the implemented
  predicate. At the time of this source audit, no 64-bit alignment policy had
  been selected; the subsequent Option A decision is recorded below.

## Distinguishing fixture (finite; later work, not run here)

One synthetic single-instance bench in the established style of
`tests/test_memory_64bit_lanes.py` (same SHA-256 pin guard; `DATA_WIDTH=64`,
`ACK_DELAY_CYCLES=2`, `STRICT_ADDRESS_CHECKS=1`, default `MEMORY_SIZE=4096`),
five operations, all `sel=FF`, driven at the same held-request cadence:

1. `W@0x40` data `0x1111111122222222` -> words 16/17 = `0x22222222`/`0x11111111`
2. `W@0x44` data `0xAAAAAAAA_BBBBBBBB` -> words 17/18 = `0xBBBBBBBB`/`0xAAAAAAAA`
3. `R@0x40` -> sliding-window oracle: `0xBBBBBBBB_22222222` (word 16 intact as
   the low word, word 17 overwritten by op 2 and returned as the high word)
4. `R@0x44` -> sliding-window oracle: `0xAAAAAAAA_BBBBBBBB`
5. Control `W@0x42` -> must `$fatal` "misaligned byte address" under **both**
   candidate policies (4-byte misalignment is rejected everywhere); expected run
   end state.

Discrimination:

- Under the current source (allowed 4-byte sliding 64-bit windows), operations
  1-4 complete with ACK at the expected completion edges and readbacks matching
  the sliding-window oracle; operation 5 ends the run with the predicted fatal.
- Under a beat-aligned-only policy (reject `addr_i[2] != 0` for 64-bit beats),
  operation 2 (W@0x44) is rejected at its first sample edge with no ACK, so the
  run diverges from the sliding-window oracle at operation 2 (fatal/missing ACK
  instead of commit).
- The control (operation 5) pins the discriminator to the 8-byte boundary
  (address bit 2) and proves the fixture does not conflate the question with
  4-byte alignment.

The fixture is finite (five operations, one compile, two oracle interpretations),
requires no production change to execute, and is not part of this task's scope;
it would be added only under a later dispatch, after or alongside the policy
decision below.

## Alignment policy decision

Decision D: for `DATA_WIDTH=64` with `STRICT_ADDRESS_CHECKS=1`, is a
word-aligned but non-beat-aligned base address (`addr_i[2] != 0`, e.g. `0x44`)
a legal sliding 64-bit window, or a misaligned access to be rejected?

- Option A (allowed sliding window): codifies the current behavior. No RTL
  change; the correction is contractual (accepted statement plus frozen-check
  documentation). The `0x40` evidence remains valid unchanged.
- Option B (beat-aligned-only): requires a production change to the strict
  predicate (line 41 would have to check the low `log2(DATA_WIDTH/8)` bits, i.e.
  `addr_i[2:0] == 0` for 64-bit), new evidence under the amended source, and
  re-acceptance of the strict-check frozen checks. The `0x40` evidence remains
  valid under this option too (`0x40` satisfies both policies).

The main coordinator selected **Option A** on 2026-12-12: preserve the current
word-aligned sliding 64-bit window, consistent with the source and the accepted
P0-B semantics table. `0x44` and overlap remain source-derived until a bounded
runtime check qualifies them. No RTL change to 8-byte beat alignment is authorized
without a selected interface contract requiring it. This decision does not close
P4-B or change the frozen 13-subphase denominator.

## Unsupported / unknown (recorded, not guessed)

- **64-to-32 core bridge:** `internal/memory.sv` defines bus-side lane order only
  (`data_i[31:0]` <-> backing word `w`, `data_i[63:32]` <-> word `w+1`,
  `w = addr >> 2` modulo capacity). Which system-physical byte addresses the two
  words correspond to — i.e. whether the low bus word carries the low or high
  physical half of a beat — is not defined by this source and not established by
  the frozen evidence; recorded as unsupported/unknown. The evidence doc likewise
  refuses any bridge or topology inference (lines 27, 52).
- **Physical memory topology** (real memory geometry, system endianness, cache
  interaction): unknown; the backing store is a synthetic 32-bit word array.
- **Non-default `MEMORY_SIZE`:** the predicate and slicing parameterize with
  `BIT_INDEX`/`CAPACITY_BYTES`, but only the default 4096 has runtime evidence;
  other capacities are deduction only.
- **`sel_i` validity rules:** the source accepts any subset of select bits (no
  contiguity or all-or-nothing policy exists); recorded as an observed property,
  not a contract.

## Verification record (this task)

Commands run at repo root in the isolated worktree (no simulator/compile/network):

```text
git rev-parse HEAD                                  -> cf7f388366afb0110eed91848f2ccef12d876711
sha256sum internal/memory.sv                        -> efaef60fbe06a7ebc9cb642fa9b5442d8cd83943fd27add9dbc091d709d19a5a
git show 11cfc522...:internal/memory.sv | sha256sum -> efaef60fbe06a7ebc9cb642fa9b5442d8cd83943fd27add9dbc091d709d19a5a
git show 0262c13:internal/memory.sv | sha256sum     -> efaef60fbe06a7ebc9cb642fa9b5442d8cd83943fd27add9dbc091d709d19a5a
git diff cf7f388 0262c13 -- internal/memory.sv      -> empty (byte-identical)
grep -n 'addr_i\[2\]' internal/memory.sv            -> no match (no bit-2 alignment check exists)
grep -n '<cited lines>' internal/memory.sv          -> all citations above confirmed
git status --short                                  -> only ?? docs/p4b-memory-64bit-alignment-boundary-2026-12-12.md
git diff --check                                    -> clean
```

## Non-claims

No new frozen gate, ISA or real-core claim, P4-B/M1/M2 closure, CFG-02 closure,
signature, or directed promotion is made. No production file, test, checklist, or
ledger was edited during the worker audit. The later coordinator decision is
recorded above; this document remains classification and fixture design only.

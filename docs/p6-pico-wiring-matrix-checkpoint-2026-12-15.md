# Phase 6 PicoRV32 wiring matrix checkpoint

This is the first bounded real-core Phase 6 matrix. It reuses the accepted
PicoRV32 Single Wishbone subword program and directed oracle under one current
Wrapper validator source pin. The historical P1C receipts and candidate files
were not edited. Phase 6 and M4 remain open.

Run from the Wrapper repository root:

```sh
python3 -m scripts.p6_pico_wiring_matrix \
  --run-root /tmp/wrapper-p6-pico-20261215-run2 \
  --output /tmp/wrapper-p6-pico-20261215-report2.json
```

The run completed with exit code 0. The immutable [matrix receipt](evidence/phase6/pico_subword_wiring/matrix.json)
has SHA-256 `f061b797fa61262496f061975cba7bac413694b182c1b5b6be3c7a273d572cf4`
and portable job key `b85de33ce945fdaecc9e200cd57b90e562e0cd100bcd0b8ccf90940dc39c2d0f`.
It pins the PicoRV32 checkout `87c89acc18994c8cf9a2311e871818e87d304568`,
its source/config, Verilator 5.054 binary, ordered command arguments, current
validation and harness inputs, program, three candidate hashes, and generated
verification-top/memory bytes. The only current-source correction to the old
qualifier pin is `core/hdl_process.py`; the moved Wishbone monitor is pinned
at its regular source path instead of its compatibility symlink. Three
Verilator builds and runs used separate scratch roots in serial.

| Candidate | Exact wiring change | Legacy signature smoke | Directed result | First mismatch | Compile seconds | Peak child RSS KiB |
| --- | --- | --- | --- | --- | ---: | ---: |
| good | Pinned direct bridge | pass | pass | none | 5.609 | 346580 |
| mask | Force all write select lanes | pass | fail | `data_events[1]`: select `0x2` became `0xf` | 5.520 | 346580 |
| read | Flip one returned bit at byte address `0x100` | pass | fail | `data_events[10]`: `0x8765ff44` became `0x8765ff45` | 5.492 | 347212 |

All three jobs completed 71 accepted and 71 responded transactions. Each
compiled and ran with return code zero, the same normalized argv and timeout,
and identical generated verification-top/memory SHA-256 values. The mask and
read mutations each change only the named wiring behavior in the pinned
candidate; they do not change the core, image, responder or oracle. The
current raw run logs reproduce the already committed, byte-identical
[good](p1c-pico-subword-small-2026-12-13.stdout.gz),
[mask](p1c-pico-mutant-mask-directed-2026-12-13.stdout.gz), and
[read](p1c-pico-mutant-read-directed-2026-12-13.stdout.gz) artifacts, so this
checkpoint links those immutable bytes instead of adding duplicate copies.

This establishes detection of **two of two selected wiring mutations** in
one real PicoRV32 Wishbone profile. It does not estimate general fault
coverage, qualify other buses or cores, or complete the representative corpus,
CI tiers, resource policy or promotion rules required by Phase 6.

# P4-B selected Vex byte-order receipt correction

The accepted [selected Vex byte-store/LBU run](p4b-vex-selected-external-byte-order-2026-12-14.md)
kept the pinned Vex source, exact 27-port plan, word-to-byte endpoint and
public Dual wrapper candidate unchanged. Its independent byte-backed sink
observed SEL `2`, lane-1 write data `0x5a`, stored word `0x11225a44`, and
the core's `lbu` result `0x5a`. That is direct evidence for the external
little-endian byte-lane policy of this selected validation machine.

`admit_vex_dual_profile` already rejects a changed source/config/plan,
candidate, endpoint operation or split-image verdict before returning its
opt-in receipt. This increment changes only that receipt's
`system_endianness` projection from `unknown` to `little` at those exact
pins, and tightens its existing pure assertion. It does not claim a
configurable endian switch, arbitrary subword access or CPU-internal
storage. The staged P2 program, candidate bytes and default generation are
unchanged. The focused receipt suite passed `13/13`; Python syntax and
diff checks passed. No HDL rerun was needed for this metadata correction.

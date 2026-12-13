# P2-C selected path identity

The public route now records the resolved target of each authored config,
selected RTL, patch and explicit include path before its canonical byte
snapshot. It checks those path identities after the snapshot, after staging,
and immediately before candidate replacement. The byte hashes continue to
check the selected target contents.

A focused adversarial public-route test starts with `chip.sv` linked to one
regular source. During mocked rendering it redirects the link to a second,
different regular source without changing the original target. Previously the
canonical hash check still passed for the original target and the replacement
source was promoted. The new path check rejects promotion and preserves the
known-good wrapper. The unchanged control still promotes the original bytes.

The test proves a stable symlink substitution across a bounded build. It does
not make path checks atomic with file reads or replacement, prove consumed
include closure, or cover an adversary that races and restores a path between
checks. P2-C and M2 remain open.

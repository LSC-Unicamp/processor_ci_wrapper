# P2-C parsed config snapshot

The public builder now hashes the exact JSON bytes it parsed and compares that
digest with the first canonical input snapshot before staging a wrapper. A
source-valid JSON newline mutation between parsing and snapshot previously
became the new baseline even though generation retained the old parsed object.
The focused public-route regression now rejects that change and preserves the
known-good wrapper. Its unchanged control promotes the same candidate bytes.

This is a byte agreement check for the selected flat config. It does not prove
complete consumed-header closure, identity of a symlinked config path, or
atomicity against a same-user writer after the final promotion checks. P2-C
and M2 remain open under the frozen criteria.

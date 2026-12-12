# NEORV32 selected config migration checkpoint

This checks the development RV-Bench config selected at SHA-256
`9077b2f91b1e5d154ed38bf36a9b173d4c19cc15c3b3a9529a7e9d720705efba`.
The preselection config remains a byte-exact historical fixture at SHA-256
`ad10a5c0ee6c4495931137c37816c0008f761fe711fd376cab870f9f68bafc87`.
The source root is the pinned external NEORV32 checkout at revision
`352535060d629fe2d268020e85b7959b83774581`; all 20 selected VHDL
sources passed the existing profile preflight. The sealed RV-Bench edition
manifest was unchanged.

Direct public Wrapper invocation (one run, private working root):

```text
python /tmp/wrapper-neorv32-selected-record-cli/main.py
  -c /tmp/rvbench-neorv32-selected-record-migration/config/cores
  -p neorv32
  -P /home/gabcro/Code/Processor_CI/RV-Bench/cores/neorv32
  -o /tmp/neorv32-public-migration-run/generated
  --expected-wrapper-sha256 64493e3971552f754a24c9d9334aef64a1d9127ef711342af9586e7f1d5fcc1c
```

The public route returned zero and promoted `neorv32.vhd` at the exact
expected SHA-256 `64493e3971552f754a24c9d9334aef64a1d9127ef711342af9586e7f1d5fcc1c`
(9,695 bytes). Its built-in signature validation produced a VCD. At launch,
MemAvailable was 23,738,756 KiB and `/tmp` had 15,860,326,400 bytes free.
The measured CLI elapsed time was 0.30 s, peak process RSS 48,144 KiB,
and private scratch size 72,381 bytes. This validates the selected public
route and signature smoke only.

The two active GHDL tests were repointed to the selected config; they no
longer synthesize an opt-in config from the old raw file. With
`NEORV32_SELECTED_CONFIG` pointing to the migration worktree they passed
2/2 against the same wrapper SHA. First fetch accepted instruction address
`0x00000000`, held for three samples, then fetched `0x00000004`; its run
finished at 95 ns (peak RSS 23,252 KiB, scratch 8,997 bytes). The separate
program used `10000093`, `0000A103`, `0020A223` to fetch, read data at
`0x00000100` with delayed ACK and value `0x12345678`, then request a write
to `0x00000104` with that value; its run finished at 286 ns (peak RSS
23,400 KiB, scratch 11,256 bytes). Both benches are bounded CPU effects,
not an ISA suite, complete memory topology, or sealed edition verification.

Historical tests that rely on the old raw config now resolve the preserved
fixture. Of four scoped historical test modules, 19 cases passed. The two
older typed-render probe cases still fail their preexisting `main.py` SHA
pin: they describe the pre-bridge state and cannot qualify current
production behavior. Their assertions were not changed. That historical
probe needs separate archival or requalification before treating a full
Wrapper suite as green.

Raw CLI argv, preflight, logs, metrics and the two GHDL checkpoint JSON
records are retained under `/tmp/neorv32-public-migration-run/` for review.
This path is local scratch evidence and is not a release artifact.

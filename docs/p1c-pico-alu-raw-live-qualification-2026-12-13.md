# Fresh selected Pico ALU/RAW qualification — 2026-12-13

`scripts/p1c_pico_alu_raw_qualify.py` is an opt-in candidate-path and SHA-256
route for the selected real 32-bit PicoRV32 native Single bridge. It checks a
regular candidate file and its caller-provided exact digest, the selected
core/config, program image, memory/top/C++ validator, edge monitor and
Verilator hashes. It requires a new isolated run root and 12 GiB available
memory plus 4 GiB free `/tmp` before building. The command copies candidate
bytes to that root with a read-only test GPR snapshot, records exact compile
and run argv/return codes/output hashes, and returns a versioned `directed`,
`failed` or `unsupported` result with first mismatch. An unsupported structure
cannot silently become a different selected core profile. Existing validation
commands are unchanged.

One fresh run selected the pinned native bridge SHA-256
`64845ec8e98e9a7415bdcf3bfc704c04dfc6d8addecd46a300aee2d098b2b65f`:

```sh
python3 scripts/p1c_pico_alu_raw_qualify.py \
  --candidate tests/fixtures/p1b_picorv32_native_single.sv \
  --candidate-sha256 64845ec8e98e9a7415bdcf3bfc704c04dfc6d8addecd46a300aee2d098b2b65f \
  --run-root /tmp/p1c-pico-live-candidate-run-1213 \
  --output /tmp/p1c-pico-live-candidate-report-1213.json
```

Preflight found 17,338,044 KiB MemAvailable and 12,370,018,304 bytes free
in `/tmp`. One Verilator compile and one short run exited zero in 5.452 and
0.004 s; overall wall time was 5.66 s, peak process RSS 346,552 KiB, and
scratch was 1,762,885 bytes. The structured
[receipt](p1c-pico-alu-raw-live-2026-12-13.json), SHA-256
`1a0a48e8c14d16ac29683ee573537886a4fde02d42256bd4cf391fc655472d1d`,
records all selected pins, argv and measurements. The instrumented wrapper
SHA-256 is `f8672e9ede7e4fa60ada9bc46203e360b7d453454a34d0829262d111c5fe9c33`.

The independent response monitor found exactly 70 accepted and 70 completed
Wishbone transfers and no first mismatch. The eight selected DATA effects
were SW 18, two LW 18, SW/LW 36, SW/LW 25 and terminal SW 5; x4–x16 matched
`18,11,44,22,22,25,15,2,18,18,36,36,25`. The production validator's
signature result is still `smoke_only`; the candidate qualifier returns
`directed` from the separate response, final readback and register checks.
The new run's raw stdout SHA-256 is
`173f41db6686beed62f173da6278781b9807ec9eb7a79e9806935e3ed64f93b6`,
identical to the already committed
[raw archive](p1c-pico-alu-raw-2026-12-13.stdout.gz), so no duplicate trace
was added. Three pure preflight/oracle/replay tests pass, including changed
terminal GPR and unsupported candidate controls.

After the successful run, the qualifier's source-only result check was
tightened to require the exact 70 accepted and completed counts, and the
archived raw stdout was replayed against that final oracle without another
HDL run. This route still selects a test-only native bridge, not arbitrary
generated Pico output. SRAI uses a positive operand; negative arithmetic
shift, other cores/topologies, and the reusable T01–T09 matrix remain open.
P1-C/M1 and the frozen checklist are unchanged.

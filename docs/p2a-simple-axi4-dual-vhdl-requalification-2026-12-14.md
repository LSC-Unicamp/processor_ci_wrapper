# Corrected simple AXI4 Dual VHDL public requalification

Foundation: Wrapper `d760c99`. The preceding
`p2a-simple-axi4-dual-selected-observation-2026-12-14.md` preserves the
first failed public attempt: its test config omitted the required bundled
VHDL adapter, so generation stopped at
`selected VHDL AXI Dual requires exactly one pinned adapter source`.
The accepted correction lists one selected core plus the exact adapter
`internal/axi4_to_wishbone.vhd`, SHA-256
`00cee624907a333161aa1b5709f35a0d1b72b32c966cdac654cfc8ee415ddf08`.
Current `main.py`, admission helper and focused test SHA-256 values were
`df7379688e61e40602322900b6ee38f6ff76485908550ae5aa6b30b7e5b3230a`,
`a179750040d529161280b4ce5dec006a8d076c566e877f0e98274d6d86538d4c`,
and `85ad0ec3a33e51c512c7ac9d350588010e2da09fb65e7150055660e1b6565f02`.

Immediately before this one run, MemAvailable was 15,266,336 KiB and free
`/tmp` space was 9,589,927,936 bytes, above the 12 GiB and 4 GiB gates.
The sole focused command, from the isolated worktree with its own scratch
root, was:

```sh
PYTEST_ADDOPTS=--basetemp=/tmp/p2a-simple-axi4-dual-vhdl-requal-d760c99/pytest \
TMPDIR=/tmp/p2a-simple-axi4-dual-vhdl-requal-d760c99 \
/usr/bin/time -f 'elapsed_s=%e peak_rss_kib=%M' \
  -o /tmp/p2a-simple-axi4-dual-vhdl-requal-d760c99/time.txt \
  python -m pytest -q \
  'tests/test_p2a_simple_axi4_dual_selected_observation.py::test_public_selected_dual_observes_before_render[True]'
```

Result: `1 passed in 0.37s`; outer elapsed 0.64 s, peak process RSS 69,440
KiB. The scratch root occupied 24,323 bytes after completion. The exact
config, selected core, and emitted wrapper SHA-256 values were
`8389a4862043ee370386d9ae1889a1b270c4adc952f70efdf7f2eea790e018dc`,
`d1e70018f71682697fb25ce0fe375316ab9f32544ac5a160c98ffbdb8b6ea85f`,
and `1d4a4c869ef11613e1429c4e1bb7998a611ff95c52cb9617b47b5c08967afe4a`.
The saved pytest stdout, stderr and GNU Time files have SHA-256
`b6533422d1630740f5655134f45127452989eca69913155ff0cdf6331ecfe21d`,
`dae1fbf41c2158a4e91708e4e775734d16a84bc256cd0dc9460d46080e52d504`,
and `28b18d9a3dcf03a18d8f2bc0ed3c577c692164632f6a9b4493c17d1c80c701f9`.

The test reached `simulate_to_check` once through its mock and emitted a
VHDL wrapper with both selected adapter generics. GHDL/Verilator selected-top
port observation executed before rendering; the mocked later validator means
this is a public admission/render check, not an AXI transaction run. The
receipt still classifies primary/core traffic as unclassified and physical
storage as unknown. P2-A and parent Phase 2 remain Open.

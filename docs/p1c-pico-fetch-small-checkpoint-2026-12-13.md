# Selected small PicoRV32 fetch candidate

This is one wrapper-only RV32I Single profile at boot address zero. The explicit
candidate is the source-native Wishbone bridge with SHA-256
`64845ec8e98e9a7415bdcf3bfc704c04dfc6d8addecd46a300aee2d098b2b65f`.
The source/core/config/tool hashes and exact compile and run argv are retained
in [the first-attempt receipt](p1c-pico-fetch-small-first-attempt-2026-12-13.json).
The six-word image is defined in `scripts/p1c_pico_fetch_candidate.py`: set
`x1=0x100`, load `5`, write it at `0x104`, read it back, write completion at
`0x3c`, then loop. The program is independent of ACT and its image/signature.

One Verilator compile (5.464 s) and one short run (0.007 s) completed with zero
process errors. Preflight had 17,149,168 KiB available memory and 12,157,906,944
free `/tmp` bytes. Peak child RSS was 347,044 KiB and scratch was 1,714,884
bytes. The response monitor passed 155 sampled edges and 32 completions; all
32 separately emitted accepted events reconciled. The first 10 completions
were CORE fetches at 0, 4, 8; DATA read `0x100=5`; CORE fetch at 12; DATA
write `0x104=5`; CORE fetch at 16; DATA read `0x104=5`; CORE fetch at 20;
DATA write `0x3c=5`. One terminal register snapshot was `x1=0x100, x2=5,
x3=5`. Subsequent completions were only reads of the terminal JAL at 20.

The initial oracle incorrectly required the DATA read before the next CORE
fetch. It reported a first mismatch at event index 2 even though the selected
core legally fetched word 8 before that DATA response. The original failed
decision and raw stdout are preserved in the linked receipt and
[compressed trace](p1c-pico-fetch-small-first-attempt-2026-12-13.stdout.gz).
The corrected source plan compares each ordered CORE and DATA stream without
requiring an inter-port order. The [saved replay](p1c-pico-fetch-small-saved-replay-2026-12-13.json)
passes the corrected oracle on the same raw run, including exact fetch words,
read/write/read responses, completion store, terminal registers, accepted
count reconciliation, and no later DATA operation. A changed fetch response,
changed DATA response, missing completion, extra post-terminal write, and
changed register snapshot fail the focused controls. Four focused pure tests,
syntax checks, and `git diff --check` pass. The live command was not rerun
after the oracle correction.

The opt-in reusable command accepts a regular `--candidate` and matching
`--candidate-sha256`, and writes a structured receipt under a new
`--run-root`. Existing Wrapper commands and defaults are unchanged. This
selected test-only native bridge does not qualify generated wrapper selection,
alternate reset timing, relocation, split memory, other cores, or the remaining
P1-C workload matrix. Legacy signature detection is recorded separately as
smoke evidence. The frozen P1-C row remains Open.

# Small PicoRV32 nonzero-base fetch checkpoint — 2026-12-13

Phase 1 §1C T02 asks for a configured fetch base and an alternate base where
the core supports one. This selected PicoRV32 Wishbone core has a
`PROGADDR_RESET` parameter. The opt-in Wrapper-local fetch qualifier now
supports the original zero profile and an explicit `0x80` profile. The latter
sets that parameter only in a private candidate copy and moves the same six
instruction words to image addresses `0x80`–`0x94`. Data at `0x100` and the
completion store at `0x3c` are unchanged. The original command defaults to
zero. ACT and the frozen checklist are unchanged.

One fresh, isolated Verilator compile and short run passed for candidate
SHA-256 `64845ec8e98e9a7415bdcf3bfc704c04dfc6d8addecd46a300aee2d098b2b65f`.
The [report](p1c-pico-fetch-nonzero-2026-12-13.json) has SHA-256
`964ef0a842ea63d03aabbdb54aa8c3b70d37ec9ff37a427638e5820d32aa9e97`;
the [raw stdout archive](p1c-pico-fetch-nonzero-2026-12-13.stdout.gz) has
SHA-256 `afc5a1d549d6d762ae7a448b4f7032b928a8fb90706ae4c2329db20eb87c4bd8`.
The report pins the source, core, config, harness and tool bytes, exact argv,
private candidate and image digests, and resource preflight. Compile/run
elapsed time was 5.505/0.004 s, peak child RSS 346,600 KiB, and scratch
1,715,828 bytes.

The saved trace has 32 accepted requests paired with 32 completions. The
first six instruction responses came from `0x80`, `0x84`, `0x88`, `0x8c`,
`0x90`, and `0x94` with the exact authored words; the selected DATA effects
were read `0x100=5`, write `0x104=5`, read `0x104=5`, and completion write
`0x3c=5`. The terminal x1/x2/x3 snapshot was `0x100/5/5`, with no later DATA
operation. The wrong zero-base oracle rejects this same trace. Six focused
pure controls, syntax and diff checks pass; no additional HDL run was needed.

This proves T02 for the one selected source-native 32-bit Single bridge and
the two explicit reset-PC values. It does not qualify generated parameter
selection, arbitrary relocation, reset reassertion, or other cores. P1-C
remains Open for the remaining small directed cases.

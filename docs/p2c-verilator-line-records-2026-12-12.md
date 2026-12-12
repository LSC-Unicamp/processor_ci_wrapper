# P2-C Verilator `line` record feasibility — 2026-12-12

## Pins and scope

This follows the [same-invocation `.d` probe](p2c-consumed-include-manifest-2026-12-12.md) in a Wrapper child worktree based on accepted foundation `514b31d2e5f272bedb3e82814466700f56ac026e`. Local `/usr/bin/verilator` reports `Verilator 5.054 2026-11-01 rev v5.054`; its SHA-256 is `d74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9`, and `/usr/bin/verilator_bin` is `bbfb523b6e1ad070f712201bfdc83c5ec4442a4246093ef11d72a41b4630f7c5`. Source SHA-256 pins: `main.py` `f191fed397ab2dfbc42d2d11f439cd996f4dc772253eb488850bcb69f6153d13`, `core/hdl_process.py` `0a9a437c3d4cdce5c85ead5c771a2871d1035c6a282946b1e8a0bc6fd96f9258`, `core/preparation_isolation.py` `76774e2bccb142773bf90388fe6034876c3c3b570292d4572c883913c9c2a2c2`, and the preceding note `4889653c96cc70f3a9aa06a98ff01aaf2f215a47cbcedbd17fe85ba2ed0e451d`.

One temporary root, `/tmp/p2c-line-records-816cqdub`, contained a tiny top and six candidate headers. Two `-E` invocations used separate empty `obj1`/`obj2` directories under that root. Each exited zero with empty stderr. Argument order was exactly:

```text
/usr/bin/verilator -E --Mdir /tmp/p2c-line-records-816cqdub/obj1 '-I/tmp/p2c-line-records-816cqdub/first dir' -I/tmp/p2c-line-records-816cqdub/second /tmp/p2c-line-records-816cqdub/chip.sv
/usr/bin/verilator -E --Mdir /tmp/p2c-line-records-816cqdub/obj2 -I/tmp/p2c-line-records-816cqdub/second '-I/tmp/p2c-line-records-816cqdub/first dir' /tmp/p2c-line-records-816cqdub/chip.sv
```

The quotes above delimit one argument containing a space; they were not passed as literal quote characters. The top includes `width.vh`, contains an inactive `NEVER_DEFINED` branch that includes `ghost.vh`, and expands `WIDTH` in a module. The selected first-directory header includes `nested.vh`. Exact authored bytes are pinned in the pure test as byte literals. Their SHA-256 values are:

| Path under root | SHA-256 |
| --- | --- |
| `chip.sv` | `e882fda7f1bd6cefedd709f7215ec55b974eabe68e76d0409a7e000c65cb630e` |
| `first dir/width.vh` | `ac74b218fb8c1c206bdc9936c18cb2b949744197376f1d3fb4e26d9130b9c0fb` |
| `first dir/nested.vh` | `88bd262ed57b946bcacf3cfdb54d542c810bec4e7630bc8b6ed30e5ccdfcd733` |
| `second/width.vh` | `7b87a76686d795fdb3acf17c5e9ecf634be696f89e8c0e24392027d02cd635d5` |
| `second/nested.vh` | `687fa409d96fe8d947ddd672671f093eba16a5bd2b465767682d82f8737800c5` |
| `first dir/ghost.vh` | `d031648ee4045a5f6ce82ff5535eb5df4abb834cd05fb7190fbd7fa5cf1e98e7` |

## Exact stdout `line` records

The following are the `line` records extracted from each invocation's stdout, in original order and with exact line numbers, paths, and flags. Stdout also contained blank/whitespace lines and a module line; the latter was `module chip; localparam int W = 3; endmodule` in probe 1 and `module chip; localparam int W = 2; endmodule` in probe 2. The record text is retained in the pure test as well.

Probe 1, `first dir` before `second`:

```text
`line 1 "/tmp/p2c-line-records-816cqdub/chip.sv" 1
`line 1 "/tmp/p2c-line-records-816cqdub/chip.sv" 0
`line 1 "/tmp/p2c-line-records-816cqdub/first dir/width.vh" 1
`line 1 "/tmp/p2c-line-records-816cqdub/first dir/width.vh" 0
`line 1 "/tmp/p2c-line-records-816cqdub/first dir/nested.vh" 1
`line 3 "/tmp/p2c-line-records-816cqdub/first dir/nested.vh" 0
`line 1 "/tmp/p2c-line-records-816cqdub/first dir/width.vh" 2
`line 2 "/tmp/p2c-line-records-816cqdub/first dir/width.vh" 0
`line 4 "/tmp/p2c-line-records-816cqdub/first dir/width.vh" 0
`line 1 "/tmp/p2c-line-records-816cqdub/chip.sv" 2
`line 2 "/tmp/p2c-line-records-816cqdub/chip.sv" 0
`line 5 "/tmp/p2c-line-records-816cqdub/chip.sv" 0
`line 7 "/tmp/p2c-line-records-816cqdub/chip.sv" 0
```

Probe 2, `second` before `first dir`:

```text
`line 1 "/tmp/p2c-line-records-816cqdub/chip.sv" 1
`line 1 "/tmp/p2c-line-records-816cqdub/chip.sv" 0
`line 1 "/tmp/p2c-line-records-816cqdub/second/width.vh" 1
`line 3 "/tmp/p2c-line-records-816cqdub/second/width.vh" 0
`line 1 "/tmp/p2c-line-records-816cqdub/chip.sv" 2
`line 2 "/tmp/p2c-line-records-816cqdub/chip.sv" 0
`line 5 "/tmp/p2c-line-records-816cqdub/chip.sv" 0
`line 7 "/tmp/p2c-line-records-816cqdub/chip.sv" 0
```

## Finding and limit

For these two invocations, full absolute `line` paths and the observed enter (`1`), current (`0`), and return (`2`) sequence identify the chosen duplicate-name header; probe 1 also identifies its nested header despite the space in the directory name. No record named the inactive `ghost.vh` or the unchosen duplicate and nested candidates. The pure test accepts only a known full path and a consistent stack, then compares the selected set with this fixture's expected set. It rejects missing selected records, basename or relative paths, unknown full paths, malformed records, and incomplete stacks.

This is a finite observation, not a completeness contract. A syntactically consistent stream can omit a whole consumed include without revealing that omission; the test can catch that only because the fixture supplies an expected set independently. These probes do not cover macro-expanded, external, generated, or other include forms, nor establish that Verilator always emits complete records. If records are incomplete or a path cannot be resolved unambiguously, a prospective consumer must report unsupported. There is no production guard from this check. P2-C remains **Open**.

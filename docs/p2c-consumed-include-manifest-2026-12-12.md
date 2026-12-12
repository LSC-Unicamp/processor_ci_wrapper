# P2-C consumed include manifest feasibility — 2026-12-12

## Pins and boundary

This finite check follows [the include completeness boundary](p2c-include-completeness-boundary-2026-12-12.md). The worktree starts at accepted foundation `0f0c609f480a5e733c800d5e284cd59b0d14a81a`. Relevant SHA-256 pins: `main.py` `f191fed397ab2dfbc42d2d11f439cd996f4dc772253eb488850bcb69f6153d13`; `core/hdl_process.py` `0a9a437c3d4cdce5c85ead5c771a2871d1035c6a282946b1e8a0bc6fd96f9258`; `core/preparation_isolation.py` `76774e2bccb142773bf90388fe6034876c3c3b570292d4572c883913c9c2a2c2`; boundary note `cfc62067db60948d488e749b16872d2c53c153de1a1913cc1c7f478887f6acfa`.

The local executable is `/usr/bin/verilator`, `Verilator 5.054 2026-11-01 rev v5.054`, SHA-256 `d74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9`. Its `/usr/bin/verilator_bin` is SHA-256 `bbfb523b6e1ad070f712201bfdc83c5ec4442a4246093ef11d72a41b4630f7c5`. Local `--help` advertises `-E`, `--MMD`, and `--Mdir`. No wrapper build, simulator run, model call, or production change was made.

## Two `-E` probes

Each probe used a fresh temporary directory and an empty isolated `obj` directory. The actual Python `subprocess.run` argument order was:

```text
/usr/bin/verilator -E --MMD --Mdir <temp>/obj -I<temp>/first -I<temp>/second <temp>/chip.sv
/usr/bin/verilator -E --MMD --Mdir <temp>/obj -I<temp>/first dir -I<temp>/second <temp>/chip.sv
```

The second `-I` argument was one argument containing the space. Both exited zero with empty stderr. `chip.sv` was exactly `` `include "width.vh"\nmodule chip; localparam int W = `WIDTH; endmodule\n `` (SHA-256 `9a449133c0a05fac25f87f3b2e510c353191705f1fd34e03685afc131d15dfde`).

| Probe | Header contents and SHA-256 | Preprocessed result | `.d` prerequisites |
| --- | --- | --- | --- |
| 1 | `first/width.vh`: `` `define WIDTH 1\n `` (`11ebed8eacd33b86231551b007a45056c07beba099b823ff5b72f8702dfd5415`); `second/width.vh`: `` `define WIDTH 2\n `` (`7b87a76686d795fdb3acf17c5e9ecf634be696f89e8c0e24392027d02cd635d5`) | `localparam int W = 1` | `verilator_bin`, `chip.sv`, `first/width.vh`, `verilator_bin`; no `second/width.vh` |
| 2 | `first dir/width.vh`: `` `include "nested.vh"\n`define WIDTH `NESTED\n `` (`ac74b218fb8c1c206bdc9936c18cb2b949744197376f1d3fb4e26d9130b9c0fb`); `first dir/nested.vh`: `` `define NESTED 3\n `` (`88bd262ed57b946bcacf3cfdb54d542c810bec4e7630bc8b6ed30e5ccdfcd733`); same `second/width.vh` | `localparam int W = 3` | `verilator_bin`, `chip.sv`, `first dir/nested.vh`, `first dir/width.vh`, `verilator_bin`; no `second/width.vh` |

The first `.d` line was the following, followed by one trailing space and newline:

```text
/tmp/p2c-manifest-probe-70zc2c6c/obj/Vchip__ver.d  : /usr/bin/verilator_bin /tmp/p2c-manifest-probe-70zc2c6c/chip.sv /tmp/p2c-manifest-probe-70zc2c6c/first/width.vh /usr/bin/verilator_bin
```

The second `.d` line was the following, followed by one trailing space and newline:

```text
/tmp/p2c-manifest-probe-lmj5w5j8/obj/Vchip__ver.d  : /usr/bin/verilator_bin /tmp/p2c-manifest-probe-lmj5w5j8/chip.sv /tmp/p2c-manifest-probe-lmj5w5j8/first dir/nested.vh /tmp/p2c-manifest-probe-lmj5w5j8/first dir/width.vh /usr/bin/verilator_bin
```

These files were emitted by the **same** `-E` invocations that produced stdout. They identify the selected duplicate and nested header in these fixtures. Their path order differs from include order; a consumer must compare full paths as a set. The synthetic test accepts only this observed one-line, whitespace-free shape with known absolute paths. It rejects a missing artifact, wrong duplicate-name pin, basename-only pin, unknown split path, and backslash escape syntax.

## Feasibility result

`-E --MMD` is supported and emits a useful `.d` file for simple paths. It does **not** yield a trustworthy general consumed-header manifest on this installation: probe 2 emitted literal unescaped spaces in prerequisite paths. A whitespace tokenizer splits `first dir/nested.vh` into two apparent paths, while guessing how to rejoin tokens would be ambiguous. The generated `Vchip__verFiles.dat` did quote paths, but it is labeled timestamp data for `--skip-identical`; this check did not establish it as a complete consumed-header contract. Likewise, stdout `\`line` records name the two selected headers, but this check did not establish their completeness for conditional, macro-expanded, external, or generated includes. `include_dirs` remains search configuration, not evidence of consumption.

The next bounded alternative is to test whether the same `-E` invocation's `\`line` records provide a complete, unambiguous include stack across a small matrix of nested, conditional, macro-expanded, external, generated, and whitespace-bearing paths, with explicit failure on missing or ambiguous records. That alternative needs a separate tool-behavior check before any production gate. P2-C remains **Open**.

# P1-D per-case VHDL RTL mutant, 2026-12-12

Base: accepted tip `97c6167a5c6dd4c028a54ebde43003f3689f2bfc`. This is a bounded synthetic GHDL 6.0.0 runtime check through `core.per_test_validation.run_per_test_validation`; the only new executable evidence is `tests/test_per_test_vhdl_rtl_mutant.py`. Both one-case calls supply the same frozen four-event `VhdlAckEvent` tuple: write `(0x20, 0xA1B2C3D4)`, read `(0x20, 0xA1B2C3D4)`, signature write `(0x3C, 5)`, final write `(0xFC, 0xC0DEF00D)`. Both supply the same final write `(0xFC, 0xC0DEF00D)`. The expectation is never edited for the negative.

Pinned inputs (SHA-256): `tests/fixtures/vhdl_response_parity/processorci_top.vhd` = `167a167327618feb215a604933595739a0da1dd1278d4179d8949986897b91ab`; `internal/memory.hex` = `5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec`. Each case gets a separate copy of that image, verified against the pinned hash. The fixture's `BAD_LOAD_ADDRESS=true` generic changes the actual RTL read from `0x20` to `0x24`, where the memory returns zero. The signature and final tohost writes remain in the RTL sequence.

The per-test API has one `vhdl_generics` map per call, not per `TestCase`. Accordingly, the test makes two independent one-case calls, under separate temporary build roots, without changing the API. The positive case has ID `positive`, image `<TMP>/positive.hex`, build `<TMP>/positive-builds/positive`, 20 simulation cycles, and 90-second subprocess timeout. The negative case has ID `rtl_mutant`, image `<TMP>/rtl_mutant.hex`, build `<TMP>/rtl_mutant-builds/rtl_mutant`, 24 cycles, and 120-second timeout. The generated verification top is checked for the case's image path and `BAD_LOAD_ADDRESS => false` or `true`; the generated testbench is checked for its case's cycle bound. The runtime captures six subprocess calls, three per case, and asserts their exact argv, cwd, and timeout.

Effective argv below uses `B=<TMP>/<case>-builds/<case>`; substitute the case's own path for every `B`. `R=/home/gabcro/orca/workspaces/processor_ci_wrapper/wrapper-p1d-vhdl-rtl-mutant` and `F=R/tests/fixtures/vhdl_response_parity/processorci_top.vhd`. The asserted argv for **each** case is:

```text
ghdl -i --std=08 --work=work --workdir=B -PB F R/internal/memory.vhd B/verification_top.vhd B/verification_tb.vhd
ghdl -m --std=08 --work=work --workdir=B -PB verification_tb
ghdl -r --std=08 --work=work --workdir=B -PB verification_tb --vcd=B/build/top.vcd
```

`cwd=B` for all three subprocesses in each case. The per-case timeout is applied to each subprocess. Generic selection is rendered into `B/verification_top.vhd`, not passed as a GHDL command argument. No extra flags or source files are supplied. The result's `command` equals the captured runtime argv; its VCD and trusted report paths are under that case's `B`.

Observed and asserted result of `python -m unittest discover -s tests -p test_per_test_vhdl_rtl_mutant.py -v`:

| Case | Generic | Result | Directed | ACK responses | First mismatch | Signature / completion | Final tohost |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `positive` | `false` | `pass`, stage `directed`, `smoke_only=false` | `passed` | 4 observed / 4 expected; read `0x20 -> 0xA1B2C3D4` | none | 1 / 1 | `0xFC = 0xC0DEF00D` |
| `rtl_mutant` | `true` | `directed_failed`, stage `directed`, `smoke_only=true` | `failed`, comparison `fail` | 4 observed / 4 expected; read `0x24 -> 0` | index 1, address field | 1 / 1 | `0xFC = 0xC0DEF00D` |

The trusted report still contains exactly one signature and completion marker in each case. The negative is an actual synthetic RTL behavior change under the *same* oracle, unlike the older per-case test whose negative changes the expected address while leaving RTL good. This does not establish ISA or real-core behavior, full SV/VHDL parity, P1-D or M1 closure, or CFG-02 equivalence. The generic's scope is the entire one-case job, so this evidence does not claim per-case generic selection inside a multi-case call.

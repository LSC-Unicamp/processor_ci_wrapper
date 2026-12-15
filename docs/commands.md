# Commands

## Generate

```bash
python main.py -p <processor> -P <source-repository> -c <config-directory> -o <output-directory>
```

`-c` defaults to `/eda/processor_ci/config`; `-o` defaults to `outputs`. `--neutral-core-config` selects a neutral core document. The opt-in `--neutral-generation` path uses a matched neutral job for supported selected routes. Existing flat configuration and legacy flags remain callable.

## Validate an existing wrapper

```bash
python main.py -p <processor> --validate --wrapper-path <wrapper.sv> --rtl-file <core.sv>
```

Repeat `--rtl-file` in compile order. Supply `--include-dir`, `--extra-flag`, VHDL library options, or memory images when the effective job needs them. `--simulation-mode strict` requests the supported stricter policy. `--report-contract-v1` emits the typed local report projection.

## Stepwise workflow and reports

```bash
python -m core.workflow_cli --help
python -m core.workflow_mcp --help
python -m core.reporting.integration_cli --help
```

The stepwise CLI uses a separate `--state-dir` and returned IDs. Its first operation is `inspect-project` with `--config`, `--source-root`, and `--frontend verilator` or `ghdl`.

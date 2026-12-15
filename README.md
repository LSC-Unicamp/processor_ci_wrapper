# ProcessorCI Wrapper

Wrapper connects a selected processor core to ProcessorCI bus, memory, clock, and reset interfaces. It consumes Discover's effective source list, generates SystemVerilog or VHDL, and can validate an existing or generated wrapper.

## Install

```bash
python3 -m venv env
. env/bin/activate
pip install -r requirements.txt
```

Verilator is needed for SystemVerilog validation and GHDL for VHDL validation. The optional MCP server additionally needs `fastmcp`.

## Commands

```bash
python main.py --help
python main.py -p <processor> -P <source-repository> -c <config-directory> -o <output-directory>
python main.py -p <processor> --validate --wrapper-path <wrapper.sv> --rtl-file <core.sv>
python -m core.workflow_cli --help
python -m core.workflow_mcp --help
python -m core.reporting.integration_cli --help
```

The legacy `-m` model option remains explicit and requires `OLLAMA_HOST` or `SERVER_URL`. Ordinary generation does not start a model service.

## Repository

| Path | Purpose |
| --- | --- |
| `main.py` | Public generation and validation CLI |
| `core/` | Input, binding, generation, validation, workflow, and report code |
| `core/data/` | Immutable observations consumed by selected production profiles |
| `internal/` | ProcessorCI adapters and validation harness assets |
| `templates/` | SystemVerilog and VHDL wrapper templates |
| `schema/` | JSON contracts |
| `tests/` | Regression tests and source fixtures |
| `docs/` | Current usage guides and limitations |

Start with the [documentation index](docs/README.md). Historical qualification reports and runner scripts remain in Git history; they are not needed to run Wrapper.

Wrapper is distributed under the [MIT License](LICENSE).

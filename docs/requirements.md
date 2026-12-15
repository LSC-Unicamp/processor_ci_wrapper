# Requirements

- Python and the packages in `requirements.txt` for the main CLI.
- Verilator for SystemVerilog compile and simulation validation.
- GHDL for VHDL analysis, elaboration and simulation validation.
- `fastmcp` only when running `core.workflow_mcp`.
- An explicit Ollama model and `OLLAMA_HOST` or `SERVER_URL` only for the legacy model-assisted route.

`python main.py --help` lists the available flags. Tool availability is checked by the selected operation; generating from known connections does not itself require a simulator.

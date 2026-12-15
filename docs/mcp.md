# Optional MCP workflow

```bash
python -m core.workflow_mcp --config <config> --source-root <checkout> --state-dir <separate-directory> --frontend verilator
```

Use `ghdl` for a VHDL job. Install `fastmcp` separately. The server follows the same bounded steps as `core.workflow_cli`: inspect the project and interface, detect the bus, select an adapter, propose connections, render a candidate, compile it, validate behavior, and read the result. Explicit patch and state-machine proposal and validation steps are also available. Each step uses returned IDs and the pinned source/config selection; a proposal is not promoted merely because an agent suggested it.

The ordinary `main.py` generation command does not require the MCP server.

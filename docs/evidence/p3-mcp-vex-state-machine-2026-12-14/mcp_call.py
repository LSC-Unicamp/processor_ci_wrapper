"""One MCP call per invocation, with an exact append-only local transcript."""

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, "/home/gabcro/orca/workspaces/processor_ci_wrapper/wrapper-foundation")
from core.workflow_mcp import create_server

ROOT = Path(__file__).resolve().parent
SOURCE = "/home/gabcro/Code/Processor_CI/RV-Bench/cores/VexRiscv"


async def main():
    tool, raw = sys.argv[1:3]
    arguments = json.loads(raw)
    server = create_server(config=str(ROOT / "VexRiscv.json"), source_root=SOURCE,
                           state_dir=str(ROOT / "state"), frontend="verilator")
    from fastmcp import Client
    async with Client(server) as client:
        reply = await client.call_tool(tool, arguments)
    if reply.is_error:
        raise RuntimeError(str(reply.content))
    response = json.loads(reply.content[0].text)
    transcript = ROOT / "agent_transcript.jsonl"
    with transcript.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps({"tool": tool, "arguments": arguments,
                                 "response": response}, sort_keys=True) + "\n")
    print(json.dumps(response, sort_keys=True))


asyncio.run(main())

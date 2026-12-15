"""One recorded FastMCP call against the saved pinned Vex real-core state."""
import asyncio
import json
import os
import sys
from pathlib import Path
sys.path.insert(0, '/home/gabcro/orca/workspaces/processor_ci_wrapper/wrapper-foundation')
os.chdir('/home/gabcro/orca/workspaces/processor_ci_wrapper/wrapper-foundation')
from core.workflow_mcp import create_server
from fastmcp import Client
ROOT = Path(__file__).resolve().parent
SOURCE = '/home/gabcro/Code/Processor_CI/RV-Bench/cores/VexRiscv'
STATE = '/tmp/wrapper-p3-vex-mcp-agent-20261214/state'
CONFIG = '/tmp/wrapper-p3-vex-mcp-agent-20261214/VexRiscv.json'
async def main():
    tool, raw = sys.argv[1:3]
    arguments = json.loads(raw)
    server = create_server(config=CONFIG, source_root=SOURCE, state_dir=STATE, frontend='verilator')
    async with Client(server) as client:
        reply = await client.call_tool(tool, arguments)
    if reply.is_error:
        raise RuntimeError(str(reply.content))
    response = json.loads(reply.content[0].text)
    with (ROOT / 'adversarial_transcript.jsonl').open('a', encoding='utf-8') as stream:
        stream.write(json.dumps({'tool': tool, 'arguments': arguments, 'response': response}, sort_keys=True) + '\n')
    print(json.dumps(response, sort_keys=True))
asyncio.run(main())

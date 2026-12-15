"""Record bounded FastMCP assertion-guard calls on pinned real failures."""
import asyncio
import json
import os
import sys
from pathlib import Path
REPO='/home/gabcro/orca/workspaces/processor_ci_wrapper/wrapper-foundation'
sys.path.insert(0,REPO)
os.chdir(REPO)
from core.workflow_mcp import create_server
from fastmcp import Client
ROOT=Path(__file__).resolve().parent
CASES={
'pico':('/tmp/wrapper-p3-mcp-agent-20aa2bbf/picorv32.json','/home/gabcro/Code/Processor_CI/RV-Bench/cores/picorv32','/tmp/wrapper-p3-mcp-agent-20aa2bbf/state'),
'vex':('/tmp/wrapper-p3-vex-mcp-agent-20261214/VexRiscv.json','/home/gabcro/Code/Processor_CI/RV-Bench/cores/VexRiscv','/tmp/wrapper-p3-vex-mcp-agent-20261214/state'),
}
async def main():
    case,tool,raw=sys.argv[1:4]
    config,source,state=CASES[case]
    arguments=json.loads(raw)
    server=create_server(config=config,source_root=source,state_dir=state,frontend='verilator')
    async with Client(server) as client:
        reply=await client.call_tool(tool,arguments)
    if reply.is_error:
        raise RuntimeError(str(reply.content))
    response=json.loads(reply.content[0].text)
    with (ROOT/'guard_transcript.jsonl').open('a',encoding='utf-8') as stream:
        stream.write(json.dumps({'case':case,'tool':tool,'arguments':arguments,'response':response},sort_keys=True)+'\n')
    print(json.dumps(response,sort_keys=True))
asyncio.run(main())

"""Local integration test. Does not establish a tunnel."""
from pathlib import Path
import asyncio
import json
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def check():
    root=Path(__file__).resolve().parents[1]
    params=StdioServerParameters(command=sys.executable,args=['-X','utf8',str(root/'remote_status.py')])
    async with stdio_client(params) as pipes, ClientSession(*pipes) as session:
        await session.initialize()
        items=(await session.list_tools()).tools
        assert [t.name for t in items]==['counts']
        assert items[0].annotations.readOnlyHint
        response=await session.call_tool('counts',{})
        data=response.structuredContent or json.loads(response.content[0].text)
        assert not response.isError and data['available']
        assert len(data['counts'])==8 and all(type(v)==int for v in data['counts'].values())
        assert set(data)=={'counts','available'}
        print('Read-only MCP counts only:',data['counts'])


if __name__=='__main__':
    asyncio.run(check())

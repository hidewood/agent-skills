"""Offline end-to-end check of the STDIO server and its background worker."""
import asyncio
from pathlib import Path
import sys
import tomllib
import uuid
import json
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT=Path(__file__).resolve().parents[1]


async def check():
    if '--registered' in sys.argv:
        cfg=tomllib.loads((Path.home()/'.codex/config.toml').read_text('utf-8-sig'))
        server=cfg['mcp_servers']['local-dispatch']
        assert server.get('enabled',True) and Path(server['args'][-1]).resolve()==ROOT/'server.py'
        assert Path(server['command']).resolve()==Path(sys.executable).resolve()
        params=StdioServerParameters(command=server['command'],args=server['args'])
    else:
        params=StdioServerParameters(command=sys.executable,args=['-X','utf8',str(ROOT/'server.py')])
    async with stdio_client(params) as pipes, ClientSession(*pipes) as session:
        await session.initialize()
        async def call(name,**kwargs):
            response=await session.call_tool('dispatch_'+name,kwargs)
            if response.isError:
                raise ValueError(response.content[0].text[:600])
            return response.structuredContent or json.loads(response.content[0].text)
        names=[t.name for t in (await session.list_tools()).tools]
        catalog=await call('catalog')
        assert 'skills' in catalog and len(names)==10
        assert 'calculate' in catalog['engineering']['intents']
        test=await call('route',project='engineering',job='route-preflight',intent='calculate',
                        goal='calculation',acceptance='input bounds',
                        options={'length_mm':200,'piece_mm':20,'gap_mm':2})
        assert test['actions']==['stock'] and not test['model_calls']
        assert (await call('context',project='engineering',skill_search='fitness'))['count']>=1
        sample=json.loads((ROOT/'examples/stock.json').read_text('utf8'))
        assert (await call('run',plan=sample))['ordered']==['capacity']
        sample['steps'][0]['options']['piece_mm']=0
        invalid=await session.call_tool('dispatch_run',{'plan':sample})
        assert invalid.isError
        job='mcp-'+uuid.uuid4().hex[:10]
        plan=dict(id=job,project='skills',goal='MCP integration',acceptance='zero audit errors',
                  steps=[dict(id='check',action='audit')])
        assert (await call('run',plan=plan))['model_calls']==[]
        await call('run',plan=plan,execute=True)
        for _ in range(120):
            await asyncio.sleep(.25)
            state=await call('status',job=job)
            if state['status'] not in ('queued','waiting','running'):
                break
        assert state['status']=='needs_review',state
        data=(await call('result',job=job,step='check'))['untrusted_result']
        assert data['errors']==[] and data['count']>0
        rerun=await call('run',plan=plan,execute=True)
        assert rerun['steps']['check']['attempts']==1
        approved=await call('review',job=job,decision='approved',note='MCP offline self-test: no audit errors')
        assert approved['status']=='approved'
        assert (await call('dashboard'))['stats']['approved']>=1
        print(json.dumps(dict(job=job,tools=names,skills=data['count'],attempts=1,status=approved['status'])))
        if '--live-engineering' in sys.argv:
            live=json.loads((ROOT/'examples/engineering.json').read_text('utf8'))
            live['id']='mcp-engineering-01'
            state=await call('run',plan=live,execute=True)
            for _ in range(250):
                if state['status'] not in ('queued','waiting','running'):
                    break
                await asyncio.sleep(1)
                state=await call('status',job=live['id'])
            if state['status'] not in ('needs_review','approved'):
                raise RuntimeError((state['status'],state['note'],live['id']))
            evidence=await call('result',job=live['id'],step='verify')
            print(json.dumps(dict(job=live['id'],status=state['status'],check=evidence,
                hosts={k:v['model'] for k,v in state['steps'].items() if 'model' in v})))
            assert evidence['untrusted_result']['passed']==8


if __name__=='__main__':
    asyncio.run(check())

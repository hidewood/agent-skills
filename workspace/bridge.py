"""Optional STDIO server for a private tunnel. Only locally pinned, offline jobs."""
from pathlib import Path
import argparse
import json
import uuid
import dispatch as d
from plan import Plan, read
from job_queue import alive
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

mcp=FastMCP('project-inbox',log_level='WARNING')


def pin(path):
    plan=Plan.model_validate(read(path))
    preview=d.preview(plan)
    if plan.allow_model or preview['model_calls']:
        raise ValueError('Only offline jobs may be pinned')
    if d.directory(plan.id).exists():raise ValueError('Choose a fresh job id')
    folder=d.STATE/'pins'
    folder.mkdir(parents=True,exist_ok=True)
    code=uuid.uuid4().hex
    with (folder/(code+'.json')).open('x',encoding='utf8') as f:
        json.dump(dict(plan=plan.model_dump(),key=preview['signature']),f)
    return code


def lookup(code):
    if len(code)!=32 or any(x not in '0123456789abcdef' for x in code):raise ValueError()
    doc=read(d.STATE/'pins'/(code+'.json'))
    p=Plan.model_validate(doc['plan'])
    if p.allow_model or d.preview(p)['signature']!=doc['key']:raise ValueError()
    return p


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=True,openWorldHint=False))
def enqueue(code:str)->dict:
    """Queue only the offline job already approved for this opaque code on this computer."""
    try:
        plan=lookup(code)
        return {'status':d.submit(plan,enqueue=True)['status'],'consumer':alive()}
    except Exception:return {'status':'unavailable'}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True,openWorldHint=False))
def progress(code:str)->dict:
    """Only return the state and counts for the specified local pin. No paths or contents."""
    try:
        plan=lookup(code)
        if not d.directory(plan.id).exists():return {'status':'ready','consumer':alive()}
        state=d.get(plan.id)
        if state['plan']!=plan.model_dump():raise ValueError()
        steps=list(state['history'].values())
        return {'status':state['status'],'passed':sum(bool(x) and x[-1]['status']=='passed' for x in steps),
                'total':len(steps),'consumer':alive()}
    except Exception:return {'status':'unavailable'}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pin',type=Path)
    opts=parser.parse_args()
    if opts.pin:print(pin(opts.pin))
    else:mcp.run(transport='stdio')

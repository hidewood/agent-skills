"""Local project CLI: scaffold, split work, stage reviewed contributions and deliver."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Literal

from pydantic import Field, model_validator
import dispatch as d
from host import ROOT
from plan import Name, Plan, Strict, RESERVED, catalog, read
from runner import run_process

PROJECTS=(ROOT.parent/'Projects' if ROOT.name=='AgentWorkspace' else ROOT/'.state'/'workspaces')
TREES=Path.home()/'.codex'/'worktrees'
SAFE_ID=re.compile('[a-z][a-z0-9_-]{0,31}')
SUITES={'python':[sys.executable,'-X','utf8','-m','unittest','discover','-s','tests','-v'],
        'pytest':[sys.executable,'-m','pytest','-q'],'node':['node','--test'],
        'go':['go','test','./...'],'cargo':['cargo','test'],'dotnet':['dotnet','test','--no-restore']}
HELPER='''# 项目开发约定

先阅读 README.md、docs/requirements.md 和 docs/decisions.md，再读取本轮任务卡。以仓库内的实际配置为准。只读取任务所需的文件。
- 独立功能用 Git 工作树，按任务卡分工。主目录用于已验收版本。不要覆盖未提交的用户修改。
- 只改分配给自己的文件，不修改仓库配置、其他任务区或主分支。独立任务保留未提交的修改供主控收集。
- 默认本地执行。外部客户端只接收明确批准的任务文本。密钥和私人数据不进入任务卡。
- 主控复核差异后在集成工作树运行测试。记录结论、证据、已知限制。通过复核后才能快进本地主分支。发布另行决定。
- 同一项目可按功能分批。调度器位置从主仓库向上找 Projects 的相邻目录 AgentWorkspace，或从本地公开模板的 .state/workspaces 向上查找 workspace。调度说明见该目录 PROJECTS.md。
- 新一轮先查 project.py list，使用 .agent 下未使用的任务编号，旧轮次的工作树仅供复核。分工前提交已审查的基线，不自动暂存用户的其他修改。
'''


def ident(value):
    if not SAFE_ID.fullmatch(value) or RESERVED.fullmatch(value):
        raise ValueError('Use 1-32 lower-case letters, digits, hyphens or underscores, start with a letter')
    return value


def target(name):
    parts=name.split('/')
    if (len(name)>120 or len(parts)>8 or any(not re.fullmatch(r'[\w-][\w .-]*',part)
        or part.endswith((' ','.')) or RESERVED.fullmatch(part.split('.')[0].lower())
        or part.casefold() in ('node_modules','__pycache__') for part in parts)
        or name.lower().endswith(('.pem','.pfx','.key','.env','.exe','.dll'))):
        raise ValueError('Use a relative source file path without dot directories, device names or secrets')
    return name


def child(root,name):
    target(name)
    p=root/name
    if p.resolve()!=p.absolute() or not p.resolve().is_relative_to(root.resolve()):
        raise ValueError('Symlink, junction or path escape')
    if p.exists() and (not p.is_file() or p.stat().st_nlink!=1):
        raise ValueError('Expected a regular, unlinked file')
    return p


def write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name('.write-'+uuid.uuid4().hex)
    tmp.write_text(data,encoding='utf8',newline='\n')
    os.replace(tmp,path)


def save(path,doc):
    write(path,json.dumps(doc,ensure_ascii=False,indent=2)+'\n')


def git(path,*args):
    proc=subprocess.run(['git','-c','core.hooksPath='+str(ROOT/'.state'/'no-hooks'),
                         '-c','commit.gpgSign=false','-c','core.autocrlf=false',
                         '-c','core.fsmonitor=false','-c','core.quotePath=false',
                         '-C',str(path),*map(str,args)],capture_output=True,
                        encoding='utf8',errors='replace',timeout=90,creationflags=d.NO_WINDOW,env=dict(os.environ))
    if proc.returncode:raise ValueError('git '+args[0]+': '+proc.stderr.strip()[-550:])
    return proc.stdout.rstrip('\n')


def clean(repo):
    if git(repo,'status','--porcelain','--untracked-files=all'):
        raise ValueError('Preserve local edits first. Working directory has changes: '+str(repo))


def head(repo):
    return git(repo,'rev-parse','HEAD')


def require_branch(repo,branch,known):
    if (repo.resolve()!=repo.absolute() or Path(git(repo,'rev-parse','--show-toplevel')).resolve()!=repo
            or git(repo,'branch','--show-current')!=branch or head(repo)!=known):
        raise ValueError('Checkout identity, branch or HEAD has changed. Review before proceeding.')


def registration(name):
    return d.STATE/'projects'/(ident(name)+'.json')


def base(name):
    repo=Path(read(registration(name))['root'])
    if not repo.is_dir() or repo.resolve()!=(PROJECTS.resolve()/ident(name)):
        raise ValueError('Unrecognized project root')
    return repo.resolve()


def new(name,goal,models=(),starter=False):
    ident(name)
    if not goal.strip() or len(goal)>600:raise ValueError('Describe the project goal briefly')
    repo=PROJECTS.resolve()/name
    with d.mutex('register-'+name):
        if name in catalog() or repo.exists() or repo.is_symlink():
            raise ValueError('Project exists. No change made.')
        repo.mkdir(parents=True)
        git(repo,'init','-b','main')
        write(repo/'README.md','# '+name+'\n\n'+goal+'\n\n参见 [开发需求](docs/requirements.md)、[决策记录](docs/decisions.md) 和 [项目约定](AGENTS.md)。\n')
        write(repo/'AGENTS.md',HELPER)
        write(repo/'CLAUDE.md','@AGENTS.md\n')
        write(repo/'.gitignore','.agent/\n.env*\n*.key\n*.pfx\n*.pem\nnode_modules/\n__pycache__/\n.venv/\n.pytest_cache/\ndist/\n')
        write(repo/'docs/requirements.md','# 目标\n\n'+goal+'\n\n## 验收场景\n\n立项时填写输入、预期输出与边界情况。\n')
        write(repo/'docs/decisions.md','# 决策与原因\n')
        write(repo/'src/.gitkeep','')
        write(repo/'tests/.gitkeep','')
        save(repo/'tasks/first.json',dict(id=name+'-01' if len(name)<=28 else name[:24]+'-first',
            project=name,goal=goal,acceptance='实现目标，覆盖正常、空输入和边界情况',suite='python',
            tasks=[dict(id='core',kind='code',file='src/core.py',instruction='实现核心逻辑'),
                   dict(id='checks',kind='test',file='tests/test_core.py',instruction='编写独立的功能测试')]))
        if starter:
            demo=ROOT/'examples'/'doc-lens'
            for item in demo.rglob('*'):
                if item.is_file() and item.suffix in ('.md','.cjs','.html','.json'):
                    path=repo/item.relative_to(demo)
                    text=item.read_text('utf8')
                    if item.name=='first.json':
                        obj=json.loads(text)
                        obj.update(project=name,id=name[:24]+'-01')
                        save(path,obj)
                    else:write(path,text)
        git(repo,'add','--','.')
        git(repo,'commit','-m','Initialize project and acceptance contract')
        save(registration(name),dict(root=str(repo),models=list(models),goal=goal))
    return {'project':name,'directory':str(repo),'baseline':head(repo),'models':list(models)}


def configure(name,clients):
    with d.mutex('project-'+ident(name)):
        reg=read(registration(name))
        reg['models']=sorted(set(clients))
        save(registration(name),reg)
        return {'project':name,'enabled':reg['models']}


class Task(Strict):
    id: Name
    kind: Literal['code','test','data','design','review']='code'
    actor: Literal['auto','codex','claude','harness','local']='auto'
    file: str
    instruction: str=Field(min_length=1,max_length=2300)

    @model_validator(mode='after')
    def allowed(self):
        ident(self.id)
        if self.id=='integration': raise ValueError('Reserved lane')
        target(self.file)
        return self


class Ticket(Strict):
    id: Name
    project: Name
    goal: str=Field(min_length=1,max_length=600)
    acceptance: str=Field(min_length=1,max_length=900)
    suite: Literal['python','node','go','dotnet','cargo','pytest']='python'
    tasks:list[Task]=Field(min_length=1,max_length=8)

    @model_validator(mode='after')
    def unique(self):
        ident(self.id)
        ident(self.project)
        files=[s.file.casefold() for s in self.tasks]
        if len(set(files))!=len(files) or len({s.id for s in self.tasks})!=len(files):
            raise ValueError('A task and file must have a unique owner')
        if any(a.startswith(b+'/') for a in files for b in files):
            raise ValueError('File and directory collide')
        return self


def route(task,enabled,authorized):
    if task.actor!='auto':
        if task.actor in ('claude','harness') and (not authorized or task.actor not in enabled):
            raise ValueError('Use a registered client and explicitly authorize model calls')
        return task.actor
    if not authorized or task.kind in ('review','design'):return 'codex'
    engine='harness' if task.kind in ('data','test') else 'claude'
    return engine if engine in enabled else 'codex'


def make_plan(t,allowed,enabled):
    lanes={}
    steps=[]
    for task in t.tasks:
        actor=route(task,enabled,allowed)
        lanes[task.id]=actor
        k='proposal-'+task.id
        deps=[]
        if actor in ('claude','harness'):
            steps.append(dict(id=k,action=actor,instruction=(
                'Create the entire contents of ONE small source file. Respond with a JSON object '
                'having ONLY a content field containing the file as a string, no markdown. '
                'No file access. '+task.instruction),timeout=115))
            deps=[k]
        steps.append(dict(id='collect-'+task.id,action='packet',needs=deps))
    return lanes,Plan.model_validate(dict(id=t.id,project=t.project,goal=t.goal,
        acceptance=t.acceptance,parallelism=min(4,len(lanes)),steps=steps,
        allow_model=any(a in ('claude','harness') for a in lanes.values())))


def folder(job):
    return d.STATE/'boards'/ident(job)


def board(job):
    path=folder(job)/'board.json'
    doc=read(path)
    if doc['ticket']['id']!=job:raise ValueError('Board identity mismatch')
    return doc


def record(b):
    save(folder(b['ticket']['id'])/'board.json',b)


def handoff(b,reason,keys):
    job=b['ticket']['id']
    data={'job':job,'reason':reason,'next':'Review locally. Do not replay an external call.',
          'tasks':[{'owner':'codex','file':t['file'],'checkout':b['paths'][t['id']]}
                   for t in b['ticket']['tasks'] if t['id'] in keys],
          'acceptance':b['ticket']['acceptance']}
    path=folder(job)/'handoff.json'
    save(path,data)
    b['handoff']=str(path)


def checkout(b,slot):
    return TREES/('aw-'+b['ticket']['id']+'-'+ident(slot))/b['ticket']['project']


def branch(b,slot):
    return 'agent/'+b['ticket']['id']+'/'+ident(slot)


def open_lanes(t,allowed=False,preview=False):
    repo=base(t.project)
    clean(repo)
    start=head(repo)
    require_branch(repo,'main',start)
    lanes,plan=make_plan(t,allowed,read(registration(t.project))['models'])
    info=d.preview(plan)
    b=dict(ticket=t.model_dump(),start=start,actors=lanes,plan=plan.model_dump(),status='preparing',paths={})
    for task in t.tasks:child(repo,task.file)
    for key in [*lanes,'integration']:
        path=checkout(b,key)
        if path.exists() or path.resolve()!=path.absolute() or git(repo,'branch','--list',branch(b,key)):
            raise ValueError('Worktree or branch already exists. Use another ticket ID.')
        b['paths'][key]=str(path)
    if preview:return dict(actors=lanes,preflight=info,paths=b['paths'])
    if d.directory(t.id).exists():raise ValueError('Dispatcher job ID already in use')
    folder(t.id).mkdir(parents=True,exist_ok=False)
    record(b)
    for key,path in b['paths'].items():
        git(repo,'worktree','add','-b',branch(b,key),path,start)
        require_branch(Path(path),branch(b,key),start)
    b.update(status='ready')
    record(b)
    return dict(job=t.id,actors=lanes,paths=b['paths'],status='ready')

def send(job,allow=False,enqueue=False):
    b=board(job)
    if b['status'] not in ('ready','submitted'):raise ValueError('Use a ready ticket')
    p=Plan.model_validate(b['plan'])
    if p.allow_model and not allow:raise ValueError('Explicit --allow-model required at submission')
    result=d.submit(p,enqueue=enqueue)
    b.update(status='submitted')
    if result['status'] in ('failed','cancelled'):
        handoff(b,result['status'],list(b['actors']))
    record(b)
    return result


def check_lane(b,task):
    path=checkout(b,task.id)
    require_branch(path,branch(b,task.id),b['start'])
    changed=git(path,'diff','HEAD','--name-only','-z','--no-renames').split('\0')
    changed+=git(path,'ls-files','--others','--exclude-standard','-z').split('\0')
    extra=set(changed)-{'',task.file}
    if extra:raise ValueError('Unexpected edit outside task '+task.id+': '+str(sorted(extra))[:220])
    return path,child(path,task.file)


def fill(job):
    """Import as plain text only. Never replace a human correction."""
    b=board(job)
    state=d.get(job)
    if b['status'] not in ('submitted','ready','drafts','handoff') or state['plan']!=b['plan']:
        raise ValueError('Ticket or plan mismatch')
    if state['status'] in d.RUNNING:raise ValueError('Wait for the running job')
    if state['status'] in ('rejected','approved'):raise ValueError('Job is closed')
    t=Ticket.model_validate(b['ticket'])
    def one(task):
        root,path=check_lane(b,task)
        if git(root,'status','--porcelain','--',task.file):
            return task.id,'existing edit'
        try:
            data=d.item(state,'collect-'+task.id)
        except ValueError:
            return task.id,'handoff'
        if data.get('route')!='draft':return task.id,'handoff'
        write(path,data['content'].rstrip('\n')+'\n')
        return task.id,'imported'
    with ThreadPoolExecutor(4) as pool:
        result=dict(pool.map(one,t.tasks))
    b.update(status='handoff' if 'handoff' in result.values() else 'drafts',outcomes=result)
    if b['status']=='handoff':
        handoff(b,'Complete these files locally',[k for k,v in result.items() if v=='handoff'])
    record(b)
    return dict(status=b['status'],results=result,paths=b['paths'],handoff=b.get('handoff'))


def candidate(b):
    p=checkout(b,'integration')
    require_branch(p,branch(b,'integration'),b['start'])
    return p


def contents(b):
    t=Ticket.model_validate(b['ticket'])
    def one(task):
        lane,path=check_lane(b,task)
        if not path.is_file() or path.stat().st_size>2_000_000:
            raise ValueError('Missing or oversized file. Complete task '+task.id)
        if not git(lane,'status','--porcelain','--',task.file):
            raise ValueError('No change for '+task.id)
        raw=path.read_bytes()
        if b'\0' in raw: raise ValueError('Expected UTF-8 source')
        raw.decode('utf8')
        return task.file,raw
    with ThreadPoolExecutor(4) as pool:
        return dict(pool.map(one,t.tasks))


def stage(job):
    b=board(job)
    if b['status'] not in ('drafts','handoff','review_diff','test_failed','tested'):
        raise ValueError('Import contributions first')
    repo=base(b['ticket']['project'])
    require_branch(repo,'main',b['start'])
    clean(repo)
    p=candidate(b)
    if b.get('tree'):
        assert_snapshot(b,p)
    else:clean(p)
    files=contents(b)
    for name,raw in files.items():
        f=child(p,name)
        f.parent.mkdir(parents=True,exist_ok=True)
        f.write_bytes(raw)
    git(p,'add','--',*files)
    tree=git(p,'write-tree')
    if tree==git(repo,'rev-parse','HEAD^{tree}'):raise ValueError('Empty integration')
    diff=git(p,'diff','--cached','--no-ext-diff','--no-textconv')
    write(folder(job)/'review.diff',diff+'\n')
    b.update(tree=tree,status='review_diff',diff=str(folder(job)/'review.diff'))
    b.pop('handoff',None)
    record(b)
    return dict(status=b['status'],snapshot=tree,review=b['diff'],checkout=str(p),
                summary=git(p,'diff','--cached','--stat'))


def assert_snapshot(b,p):
    if (git(p,'write-tree')!=b['tree'] or git(p,'diff','--name-only')
            or git(p,'ls-files','--others','--exclude-standard')):
        raise ValueError('Candidate changed after staging, review the integration checkout')


def test(job,snapshot):
    b=board(job)
    if b['status'] not in ('review_diff','tested','test_failed') or b['tree']!=snapshot:
        raise ValueError('Review diff before testing the specified snapshot')
    p=candidate(b)
    assert_snapshot(b,p)
    b.update(status='test_failed')
    handoff(b,'Inspect the staged diff and local tests.log. Repair in the assigned checkout and restage.',list(b['actors']))
    record(b)
    suite=b['ticket']['suite']
    git(p,'diff','--cached','--check')
    rc,out,err=run_process(SUITES[suite],p,180,lambda:False)
    log=out+'\n'+err
    write(folder(job)/'tests.log',log[-65536:])
    if suite=='python' and not re.search(r'Ran [1-9]\d* tests? in ',log):rc=1
    if suite=='node' and not re.search(r'# pass [1-9]\d*',log):rc=1
    assert_snapshot(b,p)
    if rc==0:
        b.update(status='tested',tested=snapshot)
        b.pop('handoff',None)
    record(b)
    return dict(status=b['status'],suite=suite,exit=rc,tail=log[-850:],log=str(folder(job)/'tests.log'),
                handoff=b.get('handoff'))


def deliver(job,snapshot,note):
    if not note.strip() or len(note)>1000:raise ValueError('Record a short review rationale')
    b=board(job)
    if b['status']!='tested' or b['tree']!=snapshot or b['tested']!=snapshot:
        raise ValueError('Only a tested, reviewed snapshot can be delivered')
    repo=base(b['ticket']['project'])
    p=candidate(b)
    assert_snapshot(b,p)
    require_branch(repo,'main',b['start'])
    clean(repo)
    state=d.get(job)
    if state['plan']!=b['plan'] or state['status'] not in ('needs_review','approved','failed'):
        raise ValueError('Run not available for delivery')
    d.check_saved(state)
    files=contents(b)
    if any(child(p,f).read_bytes()!=raw for f,raw in files.items()):
        raise ValueError('A contribution has changed. Stage and retest.')
    commit=git(p,'commit-tree',snapshot,'-p',b['start'],'-m','Deliver '+job+' after local checks')
    require_branch(repo,'main',b['start'])
    clean(repo)
    git(repo,'merge','--ff-only',commit)
    if head(repo)!=commit:raise ValueError('Verify checkout state')
    b.update(status='delivered',commit=commit,review=note)
    record(b)
    # Preserve previous checkouts as review evidence, keep an independent log of accepted changes.
    save(repo/'.agent'/'deliveries'/(job+'.json'),
         dict(job=job,commit=commit,review=note,suite=b['ticket']['suite'],snapshot=snapshot))
    if state['status']=='needs_review':d.review(job,'approved',note)
    return dict(status=b['status'],project=str(repo),commit=commit,review=note)


def overview():
    projects=[]
    tickets=[]
    for f in sorted((d.STATE/'projects').glob('*.json')):
        reg=read(f)
        projects.append(dict(name=f.stem,root=reg['root'],goal=reg['goal'],clients=reg['models']))
    for f in (d.STATE/'boards').glob('*/board.json'):
        b=read(f)
        tickets.append(dict(job=f.parent.name,project=b['ticket']['project'],status=b['status'],
                            actors=b['actors'],paths=b['paths'],review=b.get('review','')))
    return {'projects':projects,'tickets':tickets}


def dashboard():
    data=overview()
    html_text=(ROOT/'projects.html').read_text('utf8')
    data['dispatch']=(d.STATE/'index.html').as_uri()
    for row in data['projects']:
        repo=Path(row['root'])
        row['uri']=repo.as_uri()
        row['app']=(repo/'index.html').as_uri() if (repo/'index.html').is_file() else None
    target=PROJECTS/'index.html'
    write(target,html_text.replace('/*PROJECTS*/',json.dumps(data,ensure_ascii=False).replace('<','\\u003c')))
    return str(target)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    ops=parser.add_subparsers(dest='op',required=True)
    p=ops.add_parser('new')
    p.add_argument('name')
    p.add_argument('--goal',required=True)
    p.add_argument('--clients',nargs='+',choices=['claude','harness'],default=[])
    p.add_argument('--starter',choices=['doc-lens'])
    ops.add_parser('list')
    p=ops.add_parser('clients')
    p.add_argument('name')
    p.add_argument('client',nargs='+',choices=['claude','harness','off'])
    for key in ('plan','prepare','run','import','stage','test','deliver','status'):
        p=ops.add_parser(key)
        if key in ('plan','prepare'):
            p.add_argument('file',type=Path)
        else:p.add_argument('job')
        if key in ('plan','prepare','run'):p.add_argument('--allow-model',action='store_true')
        if key=='run':p.add_argument('--enqueue',action='store_true')
        if key in ('test','deliver'):p.add_argument('snapshot')
        if key=='deliver':p.add_argument('note')
    a=parser.parse_args()
    if a.op=='new':result=new(a.name,a.goal,a.clients,a.starter)
    elif a.op=='clients':
        if 'off' in a.client and len(a.client)>1:raise ValueError('Use off by itself')
        result=configure(a.name,[] if a.client==['off'] else a.client)
    elif a.op=='list':result=overview()
    elif a.op in ('plan','prepare'):
        t=Ticket.model_validate(read(a.file))
        with d.mutex('board-'+t.id):
            result=open_lanes(t,a.allow_model,a.op=='plan')
    else:
        with d.mutex('board-'+ident(a.job)):
            if a.op=='status':return board(a.job)
            if a.op=='run':result=send(a.job,a.allow_model,a.enqueue)
            elif a.op=='import':result=fill(a.job)
            elif a.op=='stage':result=stage(a.job)
            elif a.op=='test':result=test(a.job,a.snapshot)
            elif a.op=='deliver':
                with d.mutex('project-'+board(a.job)['ticket']['project']):
                    result=deliver(a.job,a.snapshot,a.note)
    if a.op!='plan':result['dashboard']=dashboard()
    return result


if __name__=='__main__':
    try:
        result=main()
        print(json.dumps(result,ensure_ascii=False,indent=2))
        sys.exit(int(result.get('status') in ('failed','cancelled','test_failed')))
    except Exception as exc:
        print(json.dumps({'error':d.explain(exc)},ensure_ascii=False),file=sys.stderr)
        sys.exit(2)

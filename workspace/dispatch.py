"""Local GPT dispatch controller. No listening port, embedded planner, or model keys."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid
import threading
from concurrent.futures import ThreadPoolExecutor,wait,FIRST_COMPLETED

from filelock import FileLock, Timeout
from pydantic import ValidationError

from host import ROOT, requested
from plan import (Plan, ENGINES, RESERVED, catalog, digest, read, validate)
from runner import execute, Cancelled, NO_WINDOW

STATE = ROOT/'.state'
RUNNING = {'queued','waiting','running'}
_write_lock = threading.RLock()


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


def directory(job):
    if not re.fullmatch('[a-z][a-z0-9_-]{0,47}',job) or RESERVED.fullmatch(job):
        raise ValueError('Invalid job id')
    return STATE/'jobs'/job


def get(job):
    return read(directory(job)/'state.json')


def save(doc):
    with _write_lock:
        _save(doc)


def _save(doc):
    doc['updated'] = timestamp()
    base = directory(doc['plan']['id'])
    tmp = base/('write-'+uuid.uuid4().hex+'.tmp')
    tmp.write_text(json.dumps(doc,ensure_ascii=False,indent=2),'utf8')
    for i in range(8):
        try:
            os.replace(tmp,base/'state.json')
            return
        except PermissionError:
            if i == 7:
                raise
            time.sleep(0.04)


@contextmanager
def mutex(key, timeout=0):
    path = STATE/'locks'
    path.mkdir(parents=True,exist_ok=True)
    with FileLock(str(path/(key+'.lock')), timeout=timeout):
        yield


def capabilities():
    return {name:dict(models={m:requested(m) for m in project.get('models',[])},
                      actions={a:{k:v for k,v in s.items() if k in
                        ('description','options','timeout','skill','artifacts','resource')}
                        for a,s in project['actions'].items()})
            for name,project in catalog().items()}


def preview(plan):
    project, key = validate(plan)
    return dict(project=plan.project, id=plan.id, signature=key,
        ordered=[s.id for s in plan.ordered()],
        parallelism=plan.parallelism,resources={s.id:resource(project,plan.model_dump(),s) for s in plan.steps},
        model_calls=[dict(step=s.id,client=s.action,requested=requested(s.action),
                         characters=len(s.instruction)) for s in plan.steps if s.action in ENGINES],
        checks=[s.action for s in plan.steps if s.action in project['actions']])


def summary(doc):
    plan = doc['plan']
    rows = {}
    for step in plan['steps']:
        records = doc['history'][step['id']]
        info = records[-1] if records else {"status":"pending"}
        rows[step["id"]] = dict(action=step['action'],attempts=len(records),**info)
    return dict(id=plan['id'],project=plan['project'],goal=plan["goal"],
                acceptance=plan['acceptance'], status=doc['status'],steps=rows,
                note=doc.get('note'),updated=doc['updated'],
                local_dir=str(directory(plan['id'])))


def item(doc, step):
    records = doc['history'].get(step)
    if not records or records[-1]['status'] != 'passed':
        raise ValueError('No completed result')
    rec = records[-1]
    folder = directory(doc['plan']['id'])/rec['folder']
    for name, expected in rec["artifacts"].items():
        path = (folder/name).resolve()
        if not path.is_relative_to(folder.resolve()) or not path.is_file() or digest(path)!=expected:
            raise ValueError("Output missing or changed; submit a new id")
    return read(folder/'result.json')


def result(job, step):
    value = item(get(job),step)
    if len(json.dumps(value, ensure_ascii=False))>32000:
        raise ValueError('Large output; inspect result.json locally')
    return {"untrusted_result":value}


def check_saved(doc):
    for step,records in doc["history"].items():
        if records and records[-1]['status']=='passed':
            item(doc,step)


@contextmanager
def acquire(key, cancelled, deadline=300):
    end = time.monotonic()+deadline
    while time.monotonic()<end:
        if cancelled():
            raise Cancelled()
        try:
            lock = FileLock(str(STATE/'locks'/(key+'.lock')))
            lock.acquire(timeout=0.5)
        except Timeout:
            continue
        try:
            yield
        finally:
            lock.release()
        return
    raise TimeoutError('Resource busy; resume later')


def explain(exc):
    if isinstance(exc,Timeout):
        return 'Job is currently locked by a worker; check status'
    if isinstance(exc, ValidationError):
        return str(exc.errors(include_input=False, include_context=False)[:2])
    if isinstance(exc, json.JSONDecodeError):
        return "Invalid JSON output or input at line "+str(exc.lineno)
    if isinstance(exc, (ValueError,RuntimeError,TimeoutError,FileNotFoundError,PermissionError)):
        return str(exc)[:320]
    return type(exc).__name__


def resource(project,plan,step):
    if step.action in ENGINES:
        return ('client-'+step.action if project.get('parallel_clients')
                and plan.get('parallelism',1)>1 else 'models')
    spec=project['actions'][step.action]
    default='cpu-'+plan['project']
    return spec.get('resource', default+'-'+step.id if spec.get('parallel_safe') else default)


def perform(doc, project, step, cancelled):
    records = doc['history'][step.id]
    if records and records[-1]['status']=='passed':
        return
    if cancelled():
        raise Cancelled()
    needs = {k:item(doc,k) for k in step.needs}
    job = doc['plan']['id']
    lock = resource(project,doc['plan'],step)
    with acquire('resource-'+lock,cancelled):
        if cancelled():
            raise Cancelled()
        relative = f'{step.id}/attempt-{len(records)+1}'
        folder = directory(job)/relative
        entry = dict(status='running', started=timestamp(), folder=relative)
        with _write_lock:
            records.append(entry)
            doc['status'] = 'running'
            save(doc)
        start = time.monotonic()
        final={}
        try:
            folder.mkdir(parents=True, exist_ok=False)
            execute(project,step,folder,needs,cancelled,final)
            final['status'] = 'passed'
        except BaseException as exc:
            final['status'] = 'cancelled' if isinstance(exc, (Cancelled,KeyboardInterrupt)) else 'failed'
            final['error'] = explain(exc)
            raise
        finally:
            with _write_lock:
                entry.update(final,seconds=round(time.monotonic()-start,3))
                save(doc)


def schedule(doc,project,plan,cancelled):
    """Admit ready nodes only. A fault stops new admissions, not unrelated in-flight work."""
    todo=plan.ordered()
    if plan.parallelism==1:
        for step in todo:
            perform(doc,project,step,cancelled)
        return
    done={key for key,h in doc['history'].items() if h and h[-1]['status']=='passed'}
    todo=[step for step in todo if step.id not in done]
    busy={}
    with ThreadPoolExecutor(plan.parallelism) as pool:
        while todo or busy:
            if cancelled():
                raise Cancelled()
            locks={pair[1] for pair in busy.values()}
            for step in list(todo):
                if len(busy)>=plan.parallelism: break
                key=resource(project,doc['plan'],step)
                if key in locks or not set(step.needs)<=done: continue
                future=pool.submit(perform,doc,project,step,cancelled)
                busy[future]=(step.id,key)
                locks.add(key)
                todo.remove(step)
            if not busy:
                raise ValueError('No runnable steps')
            for future in wait(busy,return_when=FIRST_COMPLETED).done:
                future.result()
                done.add(busy.pop(future)[0])


def worker(job):
    with mutex('job-'+job,3):
        doc = get(job)
        if doc['status'] != 'queued':
            return summary(doc)
        cancelled = (directory(job)/'STOP').exists
        try:
            plan = Plan.model_validate(doc['plan'])
            doc['status']='waiting'
            save(doc)
            with acquire('project-'+plan.project, cancelled):
                project,key = validate(plan)
                if doc['key'] != key:
                    raise ValueError("Action or watched input changed; use a new id")
                check_saved(doc)
                schedule(doc,project,plan,cancelled)
                if cancelled():
                    raise Cancelled()
                check_saved(doc)
                doc['status']='needs_review'
        except (Cancelled,KeyboardInterrupt):
            doc['status']='cancelled'
        except Exception as e:
            doc.update(status='failed', note=explain(e))
        save(doc)
        return summary(doc)


def launch(job, background):
    if not background:
        return worker(job)
    try:
        subprocess.Popen([sys.executable,'-X','utf8',str(ROOT/'dispatch.py'),'_worker',job],
            cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=NO_WINDOW, start_new_session=os.name!='nt')
    except OSError as e:
        with mutex('job-'+job):
            doc=get(job)
            doc.update(status='failed',note=explain(e))
            save(doc)
    return summary(get(job))


def submit(plan, background=False, enqueue=False):
    _,key = validate(plan)
    job = plan.id
    path = directory(job)
    # A running job holds its own lock. Polling and duplicate submits are read-only.
    with mutex('create-'+job,4):
        if (path/'state.json').is_file():
            doc = get(job)
            if doc['key']!=key:
                raise ValueError('Job id is bound to another input or project version')
            check_saved(doc)
            return summary(doc)
        path.mkdir(parents=True,exist_ok=True)
        doc = dict(plan=plan.model_dump(),key=key,status='queued',created=timestamp(),inbox=enqueue,
                   history={s.id:[] for s in plan.steps})
        save(doc)
    return summary(doc) if enqueue else launch(job,background)


def resume(job, retry_models=False, background=False):
    with mutex('job-'+job):
        doc=get(job)
        if doc['status'] not in RUNNING|{'failed','cancelled'}:
            raise ValueError('Job is already completed')
        plan=Plan.model_validate(doc['plan'])
        if validate(plan)[1] != doc['key']:
            raise ValueError('Configuration or watched inputs changed; use new id')
        check_saved(doc)
        for step in plan.steps:
            hist=doc['history'][step.id]
            if not hist or hist[-1]['status']=='passed':
                continue
            if step.action in ENGINES and not retry_models:
                raise ValueError('Explicit retry_models required for another paid call')
            if hist[-1]['status']=='running':
                hist[-1]['status']='interrupted'
        (directory(job)/'STOP').unlink(missing_ok=True)
        doc.update(status='queued',note=None)
        save(doc)
    return launch(job,background)


def cancel(job):
    doc=get(job)
    if doc['status'] in RUNNING:
        (directory(job)/'STOP').touch()
        return dict(id=job,cancel_requested=True)
    return dict(id=job,cancel_requested=False,status=doc['status'])


def review(job,decision,note):
    if decision not in ('approved','rejected') or not note.strip() or len(note)>1500:
        raise ValueError('A decision and 1–1500 character rationale are required')
    with mutex('job-'+job):
        doc=get(job)
        if doc["status"]!='needs_review':
            raise ValueError('No pending review')
        if decision=='approved':
            check_saved(doc)
        doc.update(status=decision,note=note)
        save(doc)
    if (STATE/'index.html').exists():
        try:
            import insights
            insights.dashboard()
        except Exception:
            pass  # Dashboard refresh is optional and cannot roll back a decision.
    return summary(doc)


def recent(limit=15):
    files=sorted((STATE/'jobs').glob('*/state.json'),key=lambda f:f.stat().st_mtime, reverse=True)
    return [{k:v for k,v in summary(read(f)).items() if k in ('id','project','status','updated')}
            for f in files[:limit]]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='cmd',required=True)
    for c in ['catalog','list','schema']:
        sub.add_parser(c)
    for c in ['plan','run']:
        group=sub.add_parser(c)
        group.add_argument('file')
        group.add_argument('--background',action='store_true')
    for c in ['status','result','resume','cancel','review','_worker']:
        group=sub.add_parser(c)
        group.add_argument('job')
        if c=='result':
            group.add_argument('step')
        if c=='resume':
            group.add_argument('--retry-models',action='store_true')
            group.add_argument('--background',action='store_true')
        if c=='review':
            group.add_argument('decision',choices=['approved','rejected'])
            group.add_argument('reason')
    args=parser.parse_args()
    try:
        data={
          'catalog':capabilities, 'list':recent, 'schema':Plan.model_json_schema,
          'plan':lambda:preview(Plan.model_validate(read(args.file))),
          'run':lambda:submit(Plan.model_validate(read(args.file)),args.background),
          'status':lambda:summary(get(args.job)), 'result':lambda:result(args.job,args.step),
          'cancel':lambda:cancel(args.job),'_worker':lambda:worker(args.job),
          'resume':lambda:resume(args.job,args.retry_models,args.background),
          'review':lambda:review(args.job,args.decision,args.reason),
        }[args.cmd]()
        print(json.dumps(data,ensure_ascii=False,indent=2))
        return int(data.get('status') in ('failed','cancelled','rejected')) if isinstance(data,dict) else 0
    except Exception as exc:
        print(json.dumps(dict(error=explain(exc)),ensure_ascii=False),file=sys.stderr)
        return 2


if __name__=='__main__':
    sys.exit(main())

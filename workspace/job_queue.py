"""Durable opt-in inbox. No HTTP server, startup registration or paid retries."""
from concurrent.futures import ThreadPoolExecutor
import argparse
import json
from pathlib import Path
import os
import subprocess
import sys
import time
import dispatch as d
from plan import Plan,read


def waiting():
    rows=[]
    for path in (d.STATE/'jobs').glob('*/state.json'):
        try:
            doc=read(path)
            if doc.get('inbox') and doc['status']=='queued' and path.parent==d.directory(doc['plan']['id']):
                rows.append((doc['created'],path.parent.name,doc['plan']['project']))
        except (ValueError,KeyError,OSError):
            continue
    return sorted(rows)


def alive():
    try:
        with d.mutex('queue-consumer'):return False
    except d.Timeout:
        return True


def status():
    return {'running':alive(),'queued':[i[1] for i in waiting()]}


def serve(once=False,capacity=2):
    with d.mutex('queue-consumer'), ThreadPoolExecutor(capacity) as workers:
        marker=d.STATE/'queue.stop'
        busy={}
        while True:
            for f in list(busy):
                if f.done():
                    try:f.result()
                    except Exception as exc:
                        print(d.explain(exc),file=sys.stderr)
                    busy.pop(f)
            if marker.exists() and not once:
                break
            for _,job,project in waiting():
                if len(busy)>=capacity:break
                if project in busy.values(): continue
                busy[workers.submit(d.worker,job)]=project
            if once and not busy and not waiting():break
            time.sleep(.35)
    return status()


def start():
    with d.mutex('queue-start'):
        if not alive():
            (d.STATE/'queue.stop').unlink(missing_ok=True)
            proc=subprocess.Popen([sys.executable,'-X','utf8',str(Path(__file__).resolve()),'serve'],
                cwd=d.ROOT,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                creationflags=d.NO_WINDOW,start_new_session=os.name!='nt')
            for _ in range(50):
                if alive():break
                if proc.poll() is not None:raise RuntimeError('Queue exited before startup')
                time.sleep(.1)
    return status()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='op',required=True)
    sub.add_parser('put').add_argument('file',type=Path)
    for op in ['drain','start','stop','serve','status']:sub.add_parser(op)
    a=parser.parse_args()
    if a.op=='put':return d.submit(Plan.model_validate(read(a.file)),enqueue=True)
    if a.op=='start':return start()
    if a.op=='stop':
        d.STATE.mkdir(exist_ok=True)
        (d.STATE/'queue.stop').touch()
    if a.op in ('drain','serve'):return serve(once=a.op=='drain')
    return status()


if __name__=='__main__':
    print(json.dumps(main(),ensure_ascii=False))

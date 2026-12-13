"""Bounded child process per step. No shell interpolation of job content."""
import json
import os
from pathlib import Path
import signal
import subprocess
import time
import host
from plan import ENGINES, digest, expand, resolve

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Cancelled(Exception):
    pass


def stop(proc):
    if proc.poll() is not None:
        return
    if os.name == 'nt':
        try:
            subprocess.run([str(Path(os.environ["SystemRoot"])/'System32/taskkill.exe'),
                            '/PID',str(proc.pid),'/T','/F'], capture_output=True,
                           creationflags=NO_WINDOW, timeout=10)
        except (OSError,subprocess.TimeoutExpired):
            pass
    else:
        try:
            os.killpg(proc.pid,signal.SIGKILL)
        except ProcessLookupError:
            pass
    if proc.poll() is None:
        proc.kill()
    proc.wait(timeout=5)


def run_process(argv, wd, timeout, cancelled, env=None, stdin=None):
    if cancelled():
        raise Cancelled()
    deadline = time.monotonic()+timeout
    proc = subprocess.Popen(argv, cwd=wd, env=dict(os.environ,PYTHONUTF8="1") | (env or {}),
        stdin=subprocess.PIPE if stdin else subprocess.DEVNULL,
        stdout=subprocess.PIPE,stderr=subprocess.PIPE, shell=False,
        start_new_session=os.name!='nt',creationflags=NO_WINDOW)
    with proc:
        data = stdin.encode('utf-8') if stdin else None
        try:
            while True:
                try:
                    remaining = max(0.001, deadline-time.monotonic())
                    stdout,stderr = proc.communicate(data, timeout=min(remaining,0.35))
                    break
                except subprocess.TimeoutExpired:
                    data = None
                    if cancelled():
                        raise Cancelled()
                    if time.monotonic() > deadline:
                        raise TimeoutError("Step timed out")
        except BaseException:
            stop(proc)
            raise
    return proc.returncode,stdout.decode('utf8','replace'),stderr.decode('utf8','replace')


def parse_json(text):
    if text.startswith("```json\n") and text.endswith("\n```"):
        text = text[8:-4]
    data = json.loads(text)
    json.dumps(data,allow_nan=False)
    return data


def execute(project,step,folder,needs,cancelled,record):
    base = resolve(project)
    model = step.action in ENGINES
    spec = {} if model else project["actions"][step.action]
    timeout = step.timeout or spec.get("timeout",90)
    if model:
        argv,env = host.command(step.action)
        wd = folder/'empty'
        wd.mkdir()
        # No goals, files, logs, context from needs, private paths or command output.
        stdin = "One text-only task. Do not use any tools. Do not delegate or access files.\n"
        if step.output == "json":
            stdin += "Return a single valid JSON value. No markdown or commentary.\n"
        stdin += step.instruction
    else:
        inputs = folder/'inputs.json'
        inputs.write_text(json.dumps(needs,ensure_ascii=False),'utf8')
        argv = expand(spec, step, folder, inputs, base)
        if Path(argv[0]).suffix.lower() in ('.cmd','.bat'):
            raise ValueError("Register an executable rather than a shell wrapper")
        wd,env,stdin = base,{},None
    rc,stdout,stderr = run_process(argv,wd,timeout,cancelled,env,stdin)
    record['exit_code'] = rc
    if not model:
        # Local diagnostic files are deliberately excluded from MCP status.
        (folder/'stdout.log').write_text(stdout[-65536:],'utf8',newline='')
        (folder/'stderr.log').write_text(stderr[-65536:],'utf8',newline='')
    if rc:
        raise RuntimeError(f"{step.action} exited {rc}" + ("; check client authentication/profile" if model else "; see local logs"))
    if model:
        data,record['model'] = host.decode(step.action,stdout)
        if step.output == "json":
            data = parse_json(data)
    else:
        if spec.get('json'):
            data = parse_json(stdout)
        else:
            data = dict(exit_code=rc, output_bytes=len(stdout)+len(stderr))
    path = folder/'result.json'
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False),'utf8')
    artifacts = {}
    for name in ['result.json',*spec.get('artifacts',[])]:
        item = (folder/name).resolve()
        if not item.is_relative_to(folder.resolve()) or not item.is_file():
            raise ValueError("Expected output missing or outside attempt folder")
        artifacts[name] = digest(item)
    record['artifacts'] = artifacts

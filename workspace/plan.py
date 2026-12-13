"""Planning is external. Only local, pre-registered actions may spawn programs."""
import hashlib
import json
import re
from pathlib import Path
import sys

from pydantic import BaseModel, ConfigDict, Field, model_validator
from typing import Annotated, Literal
from host import ROOT, requested

Name = Annotated[str, Field(pattern=r'^[a-z][a-z0-9_-]{0,47}$')]
ENGINES = ('claude', 'harness')
RESERVED = re.compile(r'^(con|prn|nul|aux|com[0-9]|lpt[0-9])$')


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, str_strip_whitespace=True)


class Step(Strict):
    id: Name
    action: Name
    needs: list[Name] = Field(default_factory=list, max_length=20)
    instruction: str = Field(default="", max_length=6000)
    output: Literal["text", "json"] = "text"
    timeout: int | None = Field(default=None, ge=1, le=7200)
    options: dict[Name, str | int] = Field(default_factory=dict, max_length=10)

    @model_validator(mode='after')
    def validate_action(self):
        if RESERVED.fullmatch(self.id) or len(set(self.needs)) != len(self.needs):
            raise ValueError("Invalid step id or duplicate dependency")
        if self.action in ENGINES:
            if not self.instruction or self.options:
                raise ValueError("A model takes an instruction, no shell arguments")
        elif self.instruction or self.output != "text":
            raise ValueError("Only models accept instruction/output")
        return self


class Plan(Strict):
    id: Name
    project: Name
    goal: str = Field(min_length=1, max_length=1000)
    acceptance: str = Field(min_length=1, max_length=1000)
    allow_model: bool = False
    parallelism: int = Field(default=1, ge=1, le=4)
    steps: list[Step] = Field(min_length=1, max_length=24)

    @model_validator(mode='after')
    def validate_graph(self):
        if RESERVED.fullmatch(self.id) or RESERVED.fullmatch(self.project):
            raise ValueError("Reserved file name")
        calls = sum(s.action in ENGINES for s in self.steps)
        if calls > 3 or (calls and not self.allow_model):
            raise ValueError("Model calls require allow_model=true and are limited to three steps")
        if len(set(s.id for s in self.steps)) != len(self.steps):
            raise ValueError('Duplicate step id')
        self.ordered()
        return self

    def ordered(self):
        done = {}
        while len(done) < len(self.steps):
            step = next((s for s in self.steps if s.id not in done and set(s.needs) <= done.keys()),None)
            if step is None:
                raise ValueError("Cyclic graph or missing prerequisite")
            done[step.id] = step
        return list(done.values())


def read(path):
    return json.loads(Path(path).read_text('utf-8-sig'))


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def catalog():
    private = ROOT/'projects.local.json'
    entries = read(private if private.exists() else ROOT/'projects.json')
    for f in (ROOT/'.state'/'projects').glob('*.json'):
        if f.stem in entries:
            raise ValueError('Duplicate project registration')
        # New projects have no arbitrary command surface. The local controller
        # creates worktrees and reviews proposed files outside the model client.
        reg=read(f)
        entries[f.stem]=dict(root=reg['root'],models=reg['models'],parallel_clients=True,
            actions={'packet':dict(argv=['{python}','-I','-X','utf8','{home}/packet.py','{inputs}'],
                                   timeout=20,parallel_safe=True,json=True,
                                   watch=[str(ROOT/'packet.py')])})
    return entries


def resolve(project):
    base = (ROOT / project['root']).resolve()
    if not base.is_dir():
        raise ValueError("Project directory unavailable")
    return base


def permitted(rule, value):
    if isinstance(rule, list):
        return isinstance(value, str) and value in rule
    if isinstance(rule, dict) and rule.get("type") == "integer":
        return type(value) is int and rule["min"] <= value <= rule["max"]
    return False


def validate(plan, projects=None):
    project = (projects if projects is not None else catalog()).get(plan.project)
    if not project:
        raise ValueError("Unknown project")
    base = resolve(project)
    actions, models, watch = {}, {}, {}
    for step in plan.ordered():
        if step.action in ENGINES:
            if step.action not in project.get("models",[]):
                raise ValueError("Project has not enabled this model client")
            models[step.action] = requested(step.action)
            if (step.timeout or 90)>120:
                raise ValueError("Model timeout cannot exceed 120 seconds")
            continue
        spec = project['actions'].get(step.action)
        if not spec or not spec.get('argv'):
            raise ValueError('Unregistered action: '+step.action)
        allowed = spec.get("options",{})
        if (set(allowed) != set(step.options)
                or set(allowed) & {"out","inputs","python","base","home"}
                or any(not permitted(allowed[k],v) for k,v in step.options.items())):
            raise ValueError("Provide exactly the registered option values")
        if step.timeout and step.timeout > spec['timeout']:
            raise ValueError("Task timeout exceeds local limit")
        for path in spec.get('watch', []):
            watch[path] = digest(base/path)
        actions[step.action] = spec
    if 'harness' in models:
        watch['@harness'] = digest(ROOT/'harness.yml')
    packed=plan.model_dump()
    if plan.parallelism==1:
        packed.pop('parallelism')  # preserve signatures of older runs
    else:
        packed['parallel_clients']=bool(project.get('parallel_clients'))
    identity = [packed, str(base), actions, models, watch]
    key = hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()
    return project, key


def expand(spec, step, out, inputs, base):
    mapping = dict(python=sys.executable, base=str(base), home=str(ROOT),
                   out=str(out), inputs=str(inputs), **step.options)
    return [part.format_map(mapping) for part in spec["argv"]]

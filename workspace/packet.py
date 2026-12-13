"""Collect one bounded proposal or an offline handoff, never execute a reply."""
import json
import sys
from pathlib import Path


def receive(values):
    if not values:
        return {'route':'manual'}
    if len(values)!=1:
        raise ValueError('One producer per packet')
    value=next(iter(values.values()))
    if isinstance(value,str):
        stripped=value.strip()
        if stripped.startswith('```') and stripped.endswith('```'):
            stripped=stripped.partition('\n')[2][:-3].strip()
        try:
            value=json.loads(stripped)
        except ValueError:
            value={'content':stripped}
    if (not isinstance(value,dict) or set(value)!={'content'} or
            not isinstance(value['content'],str) or not value['content'].strip()
            or len(value['content'])>30000 or '\0' in value['content']):
        return {'route':'manual','reason':'Invalid proposal. Inspect producer and correct locally.'}
    return {'route':'draft','content':value['content']}


if __name__=='__main__':
    print(json.dumps(receive(json.loads(Path(sys.argv[1]).read_text('utf8'))),ensure_ascii=False))

"""Bounded local CLI adapters. Secrets stay in the host's own profile."""
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CLAUDE = Path(os.getenv('DISPATCH_CLAUDE_EXE', Path.home() /
    'AppData/Roaming/npm/node_modules/@anthropic-ai/claude-code/bin/claude.exe'))
DSH = Path(os.getenv('DISPATCH_DSH_HOME', Path.home() / 'AppData/Local/DeepSeekHarness'))
FLASH = 'deepseek-flash[1m]'


def command(engine):
    if engine == 'claude':
        return [str(CLAUDE), '-p', '--model', FLASH, '--output-format', 'json',
                '--permission-mode', 'dontAsk', '--tools', '', '--max-turns', '1',
                '--strict-mcp-config', '--mcp-config', '{"mcpServers":{}}',
                '--settings', '{"disableAllHooks":true}', '--setting-sources', 'user',
                '--no-session-persistence'], {}
    if engine == 'harness':
        return [str(DSH/'DeepSeek Harness.exe'), '--expose-internals',
                str(DSH/'resources/app.asar/dsh/node_modules/@deepseek-ai/dsh-desktop-host/lib/cli.js'),
                '--profile', 'headless', '--patch', str(ROOT/'harness.yml'),
                '--permission-mode', 'read-only', '--approval-policy', 'never',
                '--json', '-'], {'ELECTRON_RUN_AS_NODE': '1', 'DSH_PERMISSION_MODE': 'read-only'}
    raise ValueError('Unsupported executor')


def requested(engine):
    if engine == "claude":
        return FLASH
    path=ROOT/'harness.yml'
    if not path.exists():
        return 'not-configured'
    match=re.search(r'^    model: "([^"]+)"',path.read_text('utf8'),re.M)
    if not match:
        raise ValueError("Invalid model overlay")
    return match[1]


def decode(engine, stdout):
    """Return only the final message and usage. Never save reasoning or raw events."""
    stats = dict(requested=requested(engine), reported=None, usage=None)
    if engine == "claude":
        msg = json.loads(stdout)
        if (msg.get('type') != 'result' or msg.get('subtype') != 'success'
                or msg.get('is_error') is not False or msg.get("permission_denials")):
            raise ValueError("Claude did not complete cleanly")
        stats["reported"] = list(msg.get("modelUsage") or {}) or None
        stats["usage"] = {k:v for k,v in (msg.get('usage') or {}).items()
                          if k.endswith('tokens') and isinstance(v, int)}
        stats["turns"] = msg.get('num_turns')
        text = msg.get("result")
    else:
        final = None
        for line in stdout.splitlines():
            if not line.strip():
                continue
            msg = json.loads(line)
            kind = msg.get("type","")
            if final or kind == 'error' or kind.startswith("tool"):
                raise ValueError("Unexpected Harness error, tool or late event")
            if kind == "status" and msg.get('usage'):
                if stats["usage"] is not None:
                    raise ValueError("Unexpected multi-step Harness response")
                stats["usage"] = {k:v for k,v in msg['usage'].items()
                                  if k.endswith('Tokens') and isinstance(v, int)}
            if kind == "final":
                final = msg
        if not final or (final.get("reason") or {}).get("kind") != "completed":
            raise ValueError("Harness output incomplete")
        text = final.get('text')
    if not isinstance(text,str) or not text.strip() or len(text)>32000:
        raise ValueError("Missing or excessive reply")
    return text.strip(), stats

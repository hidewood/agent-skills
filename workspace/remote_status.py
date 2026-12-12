"""Optional read-only STDIO endpoint. No data leaves the host without a separate connection."""
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from collections import Counter
from insights import jobs

server=FastMCP("dispatch-counts",log_level='WARNING')


@server.tool(annotations=ToolAnnotations(readOnlyHint=True,openWorldHint=False))
def counts() -> dict:
    """Return counts per state only. No names, identifiers, paths, client usage, or prompts."""
    states=('queued','waiting','running','cancelled','failed','needs_review','approved','rejected')
    try:
        totals=Counter(doc['status'] for doc in jobs())
    except Exception:
        return {'available':False}
    return {'available':True,'counts':{key:totals[key] for key in states}}


if __name__=='__main__':
    server.run(transport='stdio')

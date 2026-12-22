"""Call our tools over MCP from another program (Module 21): start the server, list its tools, call two of them.

Run:  uv run python -m app.llm.mcp_client
"""
import asyncio
import json
import os
import sys

from mcp import Client, StdioServerParameters


def server_params() -> StdioServerParameters:
    """Start `python -m app.llm.mcp_server` with this interpreter, in this folder, with this environment."""
    return StdioServerParameters(command=sys.executable, args=["-m", "app.llm.mcp_server"],
                                 env=dict(os.environ), cwd=os.getcwd())


def text_of(result) -> str:
    return "".join(getattr(part, "text", "") for part in result.content)


async def demo(server=None) -> dict:
    async with Client(server or server_params()) as client:
        tools = [t.name for t in (await client.list_tools()).tools]
        counted = json.loads(text_of(await client.call_tool("count_by_status", {"status": "new"})))
        bad = json.loads(text_of(await client.call_tool("get_record", {"key": "not-an-id"})))
    return {"tools": tools, "count_by_status": counted, "get_record(not-an-id)": bad}


if __name__ == "__main__":
    for name, value in asyncio.run(demo()).items():
        print(f"{name}: {json.dumps(value)}")

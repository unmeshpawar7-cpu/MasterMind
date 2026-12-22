"""Our read-only tools over MCP, the Model Context Protocol (Module 21), so any MCP-aware AI app can use them.

Run it (stdio, as MCP clients start it):   uv run python -m app.llm.mcp_server
Try it:                                   uv run python -m app.llm.mcp_client
The same checked Toolbox as the API's assistant: arguments are validated, nothing is ever changed.
It reads the database in DATABASE_URL (default db/dev.db).
"""
from functools import lru_cache

from mcp.server.mcpserver import MCPServer

from app.api.repository import SqlRepository
from app.llm.chunking import build_chunks
from app.llm.search import Retriever
from app.llm.tools import Toolbox

server = MCPServer(name="ticket-desk", instructions="Read-only tools over the ticket desk: counts, one ticket, the handbook.")


@lru_cache(maxsize=1)
def toolbox() -> Toolbox:
    return Toolbox(SqlRepository(), Retriever(build_chunks()))


@server.tool()
def count_by_status(status: str) -> dict:
    """How many tickets have this status (new, in_progress, pending, resolved or closed)."""
    return toolbox().run("count_by_status", {"status": status})


@server.tool()
def get_record(key: str) -> dict:
    """One ticket by its ID, for example T-101: customer, status, estimate and opening date."""
    return toolbox().run("get_record", {"key": key})


@server.tool()
def search_handbook(query: str) -> dict:
    """The three best extracts of the support handbook for these words, each with its id."""
    return toolbox().run("search_handbook", {"query": query})


if __name__ == "__main__":
    server.run("stdio")

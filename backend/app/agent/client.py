import os
from contextlib import asynccontextmanager

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


@asynccontextmanager
async def connect(header):
    endpoint = os.getenv("MCP_URL", "http://127.0.0.1:8765/mcp")
    local = httpx.URL(endpoint).host in {"localhost", "127.0.0.1", "::1"}
    async with httpx.AsyncClient(
        headers={"Authorization": header}, timeout=25, trust_env=not local
    ) as http:
        async with streamable_http_client(endpoint, http_client=http) as (read, write, _):
            async with ClientSession(read, write) as client:
                await client.initialize()
                yield client

import os
from contextlib import asynccontextmanager

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


@asynccontextmanager
async def connect(header):
    async with httpx.AsyncClient(headers={"Authorization": header}, timeout=25) as http:
        async with streamable_http_client(
            os.getenv("MCP_URL", "http://127.0.0.1:8765/mcp"), http_client=http
        ) as (read, write, _):
            async with ClientSession(read, write) as client:
                await client.initialize()
                yield client

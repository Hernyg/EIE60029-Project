"""Check the installed stdio server and advertised tool schemas without calling campus APIs."""

import asyncio
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def smoke():
    config = StdioServerParameters(
        command=sys.executable,
        args=["campus_tools.py"],
        env={**os.environ, "CAMPUS_SESSION_TOKEN": "synthetic-protocol-smoke"},
    )
    async with (
        stdio_client(config) as (stdin, stdout),
        ClientSession(stdin, stdout) as session,
    ):
        init = await session.initialize()
        assert "ambiguous" in init.instructions
        tools = {tool.name: tool for tool in (await session.list_tools()).tools}
        assert tools["confirm_action"].annotations.destructiveHint
        result = await session.call_tool("prepare_classroom_application", {})
        assert not result.isError
        assert result.structuredContent["missing"] == [
            "room_id",
            "starts_at",
            "ends_at",
            "purpose",
        ]


if __name__ == "__main__":
    asyncio.run(smoke())

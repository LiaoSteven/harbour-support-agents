import subprocess
import sys

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.shared.exceptions import McpError


class ToolUnavailable(RuntimeError):
    pass


class ToolClient:
    def __init__(self, timeout):
        self.timeout = timeout
        self.server = StdioServerParameters(
            command=sys.executable, args=["-m", "support_agents.mcp_server"], cwd=None,
        )

    async def call(self, name, arguments, result_type):
        try:
            async with stdio_client(self.server) as (read, write):
                async with ClientSession(read, write) as session:
                    with anyio.fail_after(self.timeout):
                        await session.initialize()
                        result = await session.call_tool(name, arguments=arguments)
                    if result.isError or result.structuredContent is None:
                        raise ToolUnavailable("Tool did not return a structured result.")
                    return result_type.model_validate(result.structuredContent)
        except (ExceptionGroup, McpError, OSError, EOFError, ValueError, subprocess.SubprocessError) as exc:
            raise ToolUnavailable("Tool response unavailable or invalid.") from exc

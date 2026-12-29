from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Optional


@dataclass
class ToolContext:
    project_id: str
    workspace: Any  # Path
    sandbox_provider: str = "local"
    github_token: str = ""
    run_id: Optional[str] = None
    agent_name: Optional[str] = None


@dataclass
class MCPTool:
    name: str
    description: str
    input_schema: dict[str, Any]
    handler: Callable[[ToolContext, dict[str, Any]], Awaitable[dict[str, Any]]]

    def to_mcp_schema(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
        }

    def to_openai_tool(self) -> dict[str, Any]:
        # OpenAI function names must match ^[a-zA-Z0-9_-]+$, so replace dots with double underscores
        return {
            "type": "function",
            "function": {
                "name": self.name.replace(".", "__"),
                "description": self.description,
                "parameters": self.input_schema,
            },
        }


class MCPRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, MCPTool] = {}

    def register(self, tool: MCPTool) -> None:
        self._tools[tool.name] = tool

    def list_tools(self) -> list[dict[str, Any]]:
        return [t.to_mcp_schema() for t in self._tools.values()]

    def list_openai_tools(self, allowlist: Optional[list[str]] = None) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for t in self._tools.values():
            if allowlist is not None and t.name not in allowlist:
                continue
            out.append(t.to_openai_tool())
        return out

    def get(self, name: str) -> Optional[MCPTool]:
        if name in self._tools:
            return self._tools[name]
        normalized = name.replace("__", ".")
        return self._tools.get(normalized)

    async def invoke(self, name: str, ctx: ToolContext, arguments: dict[str, Any]) -> dict[str, Any]:
        tool = self.get(name)
        if not tool:
            return {"ok": False, "error": f"Unknown MCP tool: {name}"}
        try:
            res = await tool.handler(ctx, arguments or {})
            return {"ok": True, "tool": tool.name, "result": res}
        except Exception as exc:
            return {"ok": False, "tool": tool.name, "error": str(exc)}


mcp_registry = MCPRegistry()

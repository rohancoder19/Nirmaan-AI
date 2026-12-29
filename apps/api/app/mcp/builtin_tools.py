from typing import Any

from app.core.events import emit_project_event
from app.mcp.registry import MCPTool, ToolContext, mcp_registry
from app.sandbox.factory import get_sandbox_provider
from app.services import deploy_service, file_service, git_service, test_service


async def _fs_list(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    files = file_service.list_flat_files(ctx.workspace, limit=int(args.get("limit", 200)))
    return {"files": files, "count": len(files)}


async def _fs_read(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    path = str(args.get("path", ""))
    content = file_service.read_workspace_file(ctx.workspace, path)
    return {"path": path, "content": content[:40000], "truncated": len(content) > 40000}


async def _fs_write(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    path = str(args.get("path", ""))
    content = str(args.get("content", ""))
    info = file_service.write_workspace_file(ctx.workspace, path, content)
    await emit_project_event(
        ctx.project_id,
        "file_changed",
        {"action": "write", "path": info["path"], "size": info["size"], "message": f"Wrote {info['path']}"},
        run_id=ctx.run_id,
        agent=ctx.agent_name,
        persist=False,
    )
    return info


async def _fs_edit(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    path = str(args.get("path", ""))
    target = str(args.get("target", ""))
    replacement = str(args.get("replacement", ""))
    info = file_service.edit_workspace_file(ctx.workspace, path, target, replacement)
    await emit_project_event(
        ctx.project_id,
        "file_changed",
        {"action": "edit", "path": path, "message": f"Edited {path}"},
        run_id=ctx.run_id,
        agent=ctx.agent_name,
        persist=False,
    )
    return info


async def _fs_delete(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    path = str(args.get("path", ""))
    file_service.delete_workspace_entry(ctx.workspace, path)
    await emit_project_event(
        ctx.project_id,
        "file_changed",
        {"action": "delete", "path": path, "message": f"Deleted {path}"},
        run_id=ctx.run_id,
        agent=ctx.agent_name,
        persist=False,
    )
    return {"deleted": path}


async def _fs_search(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    query = str(args.get("query", ""))
    hits = file_service.search_workspace(ctx.workspace, query, max_results=int(args.get("max_results", 40)))
    return {"hits": hits, "count": len(hits)}


async def _shell_exec(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    command = str(args.get("command", ""))
    timeout = int(args.get("timeout", 120))
    provider = get_sandbox_provider(ctx.sandbox_provider)
    res = await provider.exec_command(ctx.project_id, ctx.workspace, command, timeout=timeout)
    return {
        "command": res.command,
        "exit_code": res.exit_code,
        "stdout": res.stdout[:12000],
        "stderr": res.stderr[:12000],
        "timed_out": res.timed_out,
        "provider": res.provider,
    }


async def _sandbox_start_server(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    provider = get_sandbox_provider(ctx.sandbox_provider)
    st = await provider.start_preview(
        ctx.project_id,
        ctx.workspace,
        command=args.get("command"),
        port=args.get("port"),
    )
    return {"running": st.running, "port": st.port, "url": st.url, "command": st.command, "logs": st.logs[-20:]}


async def _sandbox_stop_server(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    provider = get_sandbox_provider(ctx.sandbox_provider)
    st = await provider.stop_preview(ctx.project_id)
    return {"running": st.running}


async def _test_run(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    return await test_service.run_automated_checks(
        ctx.project_id,
        ctx.workspace,
        preview_url=args.get("preview_url"),
        sandbox_provider=ctx.sandbox_provider,
    )


async def _git_status(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    return await git_service.get_git_status(ctx.workspace)


async def _git_diff(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    return {"diff": await git_service.get_git_diff(ctx.workspace, args.get("path"))}


async def _git_commit(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    return await git_service.commit_all(ctx.workspace, str(args.get("message", "chore: agent update")))


async def _github_create_repo(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    return await git_service.create_github_repo(
        ctx.github_token,
        name=str(args.get("name", "")),
        description=str(args.get("description", "")),
        private=bool(args.get("private", True)),
    )


async def _deploy_prepare(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    return await deploy_service.prepare_deployment_configs(
        ctx.workspace,
        project_name=str(args.get("project_name", "nirmaan-app")),
        provider=str(args.get("provider", "docker")),
    )


async def _db_inspect(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    files = file_service.list_flat_files(ctx.workspace, limit=250)
    db_files = [
        f for f in files
        if any(k in f.lower() for k in ("schema", "migration", "prisma", "models", "sql", "seed", "alembic", "drizzle"))
    ]
    return {"database_files": db_files, "count": len(db_files)}


def register_builtin_tools() -> None:
    tools = [
        MCPTool(
            name="fs.list",
            description="List files inside the project workspace (ignores node_modules, .git, __pycache__, etc.).",
            input_schema={"type": "object", "properties": {"limit": {"type": "integer", "default": 200}}},
            handler=_fs_list,
        ),
        MCPTool(
            name="fs.read",
            description="Read the UTF-8 contents of a file in the project workspace.",
            input_schema={
                "type": "object",
                "properties": {"path": {"type": "string", "description": "Relative file path"}},
                "required": ["path"],
            },
            handler=_fs_read,
        ),
        MCPTool(
            name="fs.write",
            description="Create or completely overwrite a file in the project workspace. Automatically creates parent directories.",
            input_schema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative file path"},
                    "content": {"type": "string", "description": "Complete file contents"},
                },
                "required": ["path", "content"],
            },
            handler=_fs_write,
        ),
        MCPTool(
            name="fs.edit",
            description="Replace an exact snippet inside an existing file with new text.",
            input_schema={
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "target": {"type": "string", "description": "Exact existing snippet to replace"},
                    "replacement": {"type": "string", "description": "Replacement snippet"},
                },
                "required": ["path", "target", "replacement"],
            },
            handler=_fs_edit,
        ),
        MCPTool(
            name="fs.delete",
            description="Delete a file or directory from the project workspace.",
            input_schema={
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
            handler=_fs_delete,
        ),
        MCPTool(
            name="fs.search",
            description="Search for a substring across files in the project workspace.",
            input_schema={
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "max_results": {"type": "integer", "default": 40},
                },
                "required": ["query"],
            },
            handler=_fs_search,
        ),
        MCPTool(
            name="shell.exec",
            description="Execute a shell command inside the isolated project sandbox (e.g., npm install, npm run build, pytest).",
            input_schema={
                "type": "object",
                "properties": {
                    "command": {"type": "string"},
                    "timeout": {"type": "integer", "default": 120},
                },
                "required": ["command"],
            },
            handler=_shell_exec,
        ),
        MCPTool(
            name="sandbox.start_server",
            description="Start the live preview dev server for the project and return its local URL and port.",
            input_schema={
                "type": "object",
                "properties": {
                    "command": {"type": "string"},
                    "port": {"type": "integer"},
                },
            },
            handler=_sandbox_start_server,
        ),
        MCPTool(
            name="sandbox.stop_server",
            description="Stop the running preview dev server for the project.",
            input_schema={"type": "object", "properties": {}},
            handler=_sandbox_stop_server,
        ),
        MCPTool(
            name="test.playwright",
            description="Run automated build/syntax checks, pytest, and Playwright headless smoke tests against preview_url.",
            input_schema={
                "type": "object",
                "properties": {"preview_url": {"type": "string"}},
            },
            handler=_test_run,
        ),
        MCPTool(
            name="db.inspect",
            description="Find schema, migration, ORM model, and seed files inside the project workspace.",
            input_schema={"type": "object", "properties": {}},
            handler=_db_inspect,
        ),
        MCPTool(
            name="git.status",
            description="Check git branch, modified files, and remote status.",
            input_schema={"type": "object", "properties": {}},
            handler=_git_status,
        ),
        MCPTool(
            name="git.diff",
            description="Show git diff of uncommitted changes.",
            input_schema={"type": "object", "properties": {"path": {"type": "string"}}},
            handler=_git_diff,
        ),
        MCPTool(
            name="git.commit",
            description="Stage all changes and create a git commit.",
            input_schema={
                "type": "object",
                "properties": {"message": {"type": "string"}},
                "required": ["message"],
            },
            handler=_git_commit,
        ),
        MCPTool(
            name="github.create_repo",
            description="Create a new GitHub repository using the configured GitHub token.",
            input_schema={
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "description": {"type": "string"},
                    "private": {"type": "boolean", "default": True},
                },
                "required": ["name"],
            },
            handler=_github_create_repo,
        ),
        MCPTool(
            name="deploy.prepare",
            description="Generate production Dockerfile, docker-compose.yml, Vercel/Railway/Render configs, and GitHub Actions CI workflow.",
            input_schema={
                "type": "object",
                "properties": {
                    "project_name": {"type": "string"},
                    "provider": {"type": "string", "default": "docker"},
                },
            },
            handler=_deploy_prepare,
        ),
    ]
    for tool in tools:
        mcp_registry.register(tool)


register_builtin_tools()

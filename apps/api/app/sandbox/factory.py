from app.core.config import get_settings
from app.sandbox.base import SandboxProvider
from app.sandbox.daytona_provider import daytona_sandbox
from app.sandbox.docker_provider import docker_sandbox
from app.sandbox.e2b_provider import e2b_sandbox
from app.sandbox.local import local_sandbox


def get_sandbox_provider(provider_name: str | None = None) -> SandboxProvider:
    name = (provider_name or get_settings().sandbox_provider or "local").lower()
    if name == "docker":
        return docker_sandbox
    if name == "e2b":
        return e2b_sandbox
    if name == "daytona":
        return daytona_sandbox
    return local_sandbox

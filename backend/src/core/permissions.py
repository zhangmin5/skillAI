"""RBAC permission definitions and checking."""

from enum import Flag, auto
from functools import wraps
from typing import Callable

from src.utils.exceptions import ForbiddenError


class Permission(Flag):
    """Permission flags for fine-grained access control."""

    # Skill permissions
    SKILL_READ = auto()
    SKILL_WRITE = auto()
    SKILL_DELETE = auto()
    SKILL_INVOKE = auto()
    SKILL_PUBLISH = auto()

    # Workflow permissions
    WORKFLOW_READ = auto()
    WORKFLOW_WRITE = auto()
    WORKFLOW_DELETE = auto()
    WORKFLOW_RUN = auto()
    WORKFLOW_PUBLISH = auto()

    # Agent permissions
    AGENT_READ = auto()
    AGENT_WRITE = auto()
    AGENT_DELETE = auto()
    AGENT_CHAT = auto()
    AGENT_PUBLISH = auto()

    # Model management
    MODEL_READ = auto()
    MODEL_WRITE = auto()
    MODEL_DELETE = auto()

    # Monitoring
    MONITOR_READ = auto()

    # Tenant management
    TENANT_MANAGE = auto()

    # Execution
    EXECUTION_READ = auto()


# Role → Permission mapping
ROLE_PERMISSIONS: dict[str, Permission] = {
    "admin": (
        Permission.SKILL_READ | Permission.SKILL_WRITE | Permission.SKILL_DELETE
        | Permission.SKILL_INVOKE | Permission.SKILL_PUBLISH
        | Permission.WORKFLOW_READ | Permission.WORKFLOW_WRITE | Permission.WORKFLOW_DELETE
        | Permission.WORKFLOW_RUN | Permission.WORKFLOW_PUBLISH
        | Permission.AGENT_READ | Permission.AGENT_WRITE | Permission.AGENT_DELETE
        | Permission.AGENT_CHAT | Permission.AGENT_PUBLISH
        | Permission.MODEL_READ | Permission.MODEL_WRITE | Permission.MODEL_DELETE
        | Permission.MONITOR_READ
        | Permission.TENANT_MANAGE
        | Permission.EXECUTION_READ
    ),
    "developer": (
        Permission.SKILL_READ | Permission.SKILL_WRITE | Permission.SKILL_INVOKE | Permission.SKILL_PUBLISH
        | Permission.WORKFLOW_READ | Permission.WORKFLOW_WRITE | Permission.WORKFLOW_RUN | Permission.WORKFLOW_PUBLISH
        | Permission.AGENT_READ | Permission.AGENT_WRITE | Permission.AGENT_CHAT | Permission.AGENT_PUBLISH
        | Permission.MODEL_READ
        | Permission.MONITOR_READ
        | Permission.EXECUTION_READ
    ),
    "operator": (
        Permission.SKILL_READ | Permission.SKILL_INVOKE
        | Permission.WORKFLOW_READ | Permission.WORKFLOW_RUN
        | Permission.AGENT_READ | Permission.AGENT_CHAT
        | Permission.MODEL_READ
        | Permission.MONITOR_READ
        | Permission.EXECUTION_READ
    ),
    "viewer": (
        Permission.SKILL_READ
        | Permission.WORKFLOW_READ
        | Permission.AGENT_READ
        | Permission.MODEL_READ
        | Permission.MONITOR_READ
        | Permission.EXECUTION_READ
    ),
}


def check_permission(user_role: str, required: Permission) -> bool:
    """Check if a role has the required permission."""
    if user_role == "admin":
        return True  # Admin has all permissions
    user_perms = ROLE_PERMISSIONS.get(user_role, Permission(0))
    return bool(user_perms & required)


def require_permission(permission: Permission):
    """Dependency factory: check that the current user has a specific permission."""

    async def _check(user=Depends("get_current_user")):
        if not check_permission(user.role, permission):
            raise ForbiddenError(f"Missing permission: {permission.name}")
        return user

    return _check

"""Tests for RBAC permission system."""

import pytest
from src.core.permissions import Permission, ROLE_PERMISSIONS, check_permission


class TestPermissions:
    def test_admin_has_all_permissions(self):
        for perm in Permission:
            assert check_permission("admin", perm) is True

    def test_developer_permissions(self):
        assert check_permission("developer", Permission.SKILL_READ) is True
        assert check_permission("developer", Permission.SKILL_WRITE) is True
        assert check_permission("developer", Permission.SKILL_INVOKE) is True
        assert check_permission("developer", Permission.MODEL_READ) is True
        assert check_permission("developer", Permission.TENANT_MANAGE) is False
        assert check_permission("developer", Permission.MODEL_DELETE) is False

    def test_operator_permissions(self):
        assert check_permission("operator", Permission.SKILL_READ) is True
        assert check_permission("operator", Permission.SKILL_INVOKE) is True
        assert check_permission("operator", Permission.SKILL_WRITE) is False
        assert check_permission("operator", Permission.AGENT_CHAT) is True
        assert check_permission("operator", Permission.WORKFLOW_RUN) is True
        assert check_permission("operator", Permission.WORKFLOW_WRITE) is False

    def test_viewer_permissions(self):
        assert check_permission("viewer", Permission.SKILL_READ) is True
        assert check_permission("viewer", Permission.MODEL_READ) is True
        assert check_permission("viewer", Permission.MONITOR_READ) is True
        assert check_permission("viewer", Permission.SKILL_WRITE) is False
        assert check_permission("viewer", Permission.SKILL_INVOKE) is False
        assert check_permission("viewer", Permission.WORKFLOW_RUN) is False

    def test_unknown_role(self):
        assert check_permission("unknown_role", Permission.SKILL_READ) is False

    def test_role_permissions_defined(self):
        assert "admin" in ROLE_PERMISSIONS
        assert "developer" in ROLE_PERMISSIONS
        assert "operator" in ROLE_PERMISSIONS
        assert "viewer" in ROLE_PERMISSIONS

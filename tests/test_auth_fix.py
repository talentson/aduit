"""
Authentication Fix Verification Tests
验证JWT认证机制修复的测试
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import HTTPException
from httpx import AsyncClient, ASGITransport


class TestAuthFix:
    """测试认证修复"""

    @pytest.mark.asyncio
    async def test_permission_checker_with_valid_db(self):
        """测试权限检查器正确使用数据库依赖注入"""
        from app.auth.jwt import require_permission

        permission_checker = require_permission("documents", "read")

        mock_user = MagicMock()
        mock_user.id = 1
        mock_user.is_superuser = False
        mock_user.role = MagicMock(value="auditor")

        mock_db = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_db.execute.return_value = mock_result

        with pytest.raises(HTTPException) as exc_info:
            await permission_checker(mock_user, mock_db)

        assert exc_info.value.status_code == 403

    @pytest.mark.asyncio
    async def test_permission_checker_superuser_bypass(self):
        """测试超级用户绕过权限检查"""
        from app.auth.jwt import require_permission

        permission_checker = require_permission("documents", "delete")

        mock_user = MagicMock()
        mock_user.id = 1
        mock_user.is_superuser = True
        mock_user.role = MagicMock(value="viewer")

        result = await permission_checker(mock_user, MagicMock())
        assert result == mock_user

    @pytest.mark.asyncio
    async def test_permission_checker_user_specific_permission(self):
        """测试用户特定权限检查"""
        from app.auth.jwt import require_permission

        permission_checker = require_permission("documents", "write")

        mock_user = MagicMock()
        mock_user.id = 1
        mock_user.is_superuser = False
        mock_user.role = MagicMock(value="viewer")

        mock_db = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = MagicMock()
        mock_db.execute.return_value = mock_result

        result = await permission_checker(mock_user, mock_db)
        assert result == mock_user

    @pytest.mark.asyncio
    async def test_permission_checker_role_permission(self):
        """测试基于角色的权限检查"""
        from app.auth.jwt import require_permission

        permission_checker = require_permission("audit_records", "create")

        mock_user = MagicMock()
        mock_user.id = 2
        mock_user.is_superuser = False
        mock_user.role = MagicMock(value="auditor")

        mock_db = AsyncMock()
        user_perm_result = MagicMock()
        user_perm_result.scalar_one_or_none.return_value = None

        role_perm_result = MagicMock()
        role_perm_result.scalar_one_or_none.return_value = MagicMock()

        mock_db.execute.side_effect = [user_perm_result, role_perm_result]

        result = await permission_checker(mock_user, mock_db)
        assert result == mock_user

    def test_imports_are_correct(self):
        """测试导入语句正确性"""
        from app.auth.jwt import (
            User,
            UserRole,
            get_db,
            Permission,
            RolePermission,
            UserPermission,
        )

        assert User is not None
        assert Permission is not None
        assert RolePermission is not None
        assert UserPermission is not None


class TestDatabaseExports:
    """测试数据库模块导出"""

    def test_database_init_exports(self):
        """测试数据库初始化文件导出完整性"""
        from app.database import (
            User,
            UserRole,
            UserPermission,
            Permission,
            RolePermission,
            AuditProject,
            AuditRecord,
        )

        assert User is not None
        assert Permission is not None
        assert RolePermission is not None
        assert UserPermission is not None


@pytest.mark.auth
class TestAuthIntegration:
    """认证集成测试"""

    @pytest.mark.asyncio
    async def test_auth_flow_with_fixed_db(self, client):
        """测试完整的认证流程"""
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "username": "testuser",
                "email": "test@example.com",
                "password": "TestPass123!",
                "full_name": "Test User",
            },
        )
        assert response.status_code in [200, 201, 400]

    @pytest.mark.asyncio
    async def test_protected_endpoint_requires_auth(self, client):
        """测试受保护端点需要认证"""
        response = await client.get("/api/v1/audit/projects")
        assert response.status_code in [401, 403]

    @pytest.mark.asyncio
    async def test_protected_endpoint_with_auth(self, client, auth_headers):
        """测试带认证的受保护端点访问"""
        response = await client.get("/api/v1/audit/projects", headers=auth_headers)
        assert response.status_code == 200


@pytest.mark.integration
class TestStaticFilePathFix:
    """静态文件路径修复测试"""

    def test_run_server_uses_absolute_paths(self):
        """测试run_server.py使用绝对路径"""
        with open("run_server.py", "r", encoding="utf-8") as f:
            content = f.read()

        assert "PROJECT_ROOT" in content
        assert "os.path.join(PROJECT_ROOT" in content
        assert 'directory="app/static"' not in content

    def test_run_simple_uses_absolute_paths(self):
        """测试run_simple.py使用绝对路径"""
        with open("run_simple.py", "r", encoding="utf-8") as f:
            content = f.read()

        assert "PROJECT_ROOT" in content
        assert "os.path.join(PROJECT_ROOT" in content
        assert 'directory=os.path.join("app"' not in content

    def test_main_uses_absolute_paths(self):
        """测试main.py使用绝对路径"""
        with open("app/main.py", "r", encoding="utf-8") as f:
            content = f.read()

        assert "os.path.dirname(__file__)" in content or "PROJECT_ROOT" in content

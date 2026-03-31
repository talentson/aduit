"""
认证API集成测试
"""

import pytest
from httpx import AsyncClient, ASGITransport
from fastapi import FastAPI

from app.main import app


@pytest.fixture
def test_app():
    """测试应用实例"""
    return app


@pytest.fixture
async def async_client(test_app):
    """异步HTTP客户端"""
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


class TestAuthAPI:
    """认证API测试类"""
    
    class TestRegister:
        """注册接口测试"""
        
        @pytest.mark.asyncio
        async def test_register_success(self, async_client):
            """测试成功注册"""
            response = await async_client.post(
                "/api/v1/auth/register",
                json={
                    "username": "newuser123",
                    "email": "newuser123@example.com",
                    "password": "securepassword123"
                }
            )
            
            assert response.status_code == 201
            data = response.json()
            assert data["success"] is True
            assert "user" in data["data"]
            assert data["data"]["user"]["username"] == "newuser123"
        
        @pytest.mark.asyncio
        async def test_register_duplicate_username(self, async_client):
            """测试重复用户名"""
            # 先注册一个用户
            await async_client.post(
                "/api/v1/auth/register",
                json={
                    "username": "duplicateuser",
                    "email": "dup1@example.com",
                    "password": "password123"
                }
            )
            
            # 再次使用相同用户名注册
            response = await async_client.post(
                "/api/v1/auth/register",
                json={
                    "username": "duplicateuser",
                    "email": "dup2@example.com",
                    "password": "password123"
                }
            )
            
            assert response.status_code == 400
        
        @pytest.mark.asyncio
        async def test_register_invalid_email(self, async_client):
            """测试无效邮箱"""
            response = await async_client.post(
                "/api/v1/auth/register",
                json={
                    "username": "testuser",
                    "email": "invalid-email",
                    "password": "password123"
                }
            )
            
            assert response.status_code == 422  # 验证错误
        
        @pytest.mark.asyncio
        async def test_register_weak_password(self, async_client):
            """测试弱密码"""
            response = await async_client.post(
                "/api/v1/auth/register",
                json={
                    "username": "testuser",
                    "email": "test@example.com",
                    "password": "12345"
                }
            )
            
            assert response.status_code == 422  # 验证错误
    
    class TestLogin:
        """登录接口测试"""
        
        @pytest.mark.asyncio
        async def test_login_success(self, async_client):
            """测试成功登录"""
            # 先注册用户
            await async_client.post(
                "/api/v1/auth/register",
                json={
                    "username": "logintest",
                    "email": "login@example.com",
                    "password": "password123"
                }
            )
            
            # 登录
            response = await async_client.post(
                "/api/v1/auth/login",
                json={
                    "username": "logintest",
                    "password": "password123"
                }
            )
            
            assert response.status_code == 200
            data = response.json()
            assert data["success"] is True
            assert "access_token" in data["data"]
            assert data["data"]["token_type"] == "bearer"
        
        @pytest.mark.asyncio
        async def test_login_wrong_password(self, async_client):
            """测试密码错误"""
            # 先注册用户
            await async_client.post(
                "/api/v1/auth/register",
                json={
                    "username": "wrongpass",
                    "email": "wrong@example.com",
                    "password": "password123"
                }
            )
            
            # 使用错误密码登录
            response = await async_client.post(
                "/api/v1/auth/login",
                json={
                    "username": "wrongpass",
                    "password": "wrongpassword"
                }
            )
            
            assert response.status_code == 401
        
        @pytest.mark.asyncio
        async def test_login_nonexistent_user(self, async_client):
            """测试用户不存在"""
            response = await async_client.post(
                "/api/v1/auth/login",
                json={
                    "username": "nonexistentuser",
                    "password": "password123"
                }
            )
            
            assert response.status_code == 401
        
        @pytest.mark.asyncio
        async def test_login_empty_credentials(self, async_client):
            """测试空凭证"""
            response = await async_client.post(
                "/api/v1/auth/login",
                json={
                    "username": "",
                    "password": ""
                }
            )
            
            assert response.status_code == 422  # 验证错误
    
    class TestGetCurrentUser:
        """获取当前用户测试"""
        
        @pytest.mark.asyncio
        async def test_get_current_user_success(self, async_client):
            """测试成功获取当前用户"""
            # 注册并登录
            await async_client.post(
                "/api/v1/auth/register",
                json={
                    "username": "currentuser",
                    "email": "current@example.com",
                    "password": "password123"
                }
            )
            
            login_response = await async_client.post(
                "/api/v1/auth/login",
                json={
                    "username": "currentuser",
                    "password": "password123"
                }
            )
            
            token = login_response.json()["data"]["access_token"]
            
            # 获取当前用户
            response = await async_client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {token}"}
            )
            
            assert response.status_code == 200
            data = response.json()
            assert data["success"] is True
            assert data["data"]["user"]["username"] == "currentuser"
        
        @pytest.mark.asyncio
        async def test_get_current_user_no_token(self, async_client):
            """测试未提供Token"""
            response = await async_client.get("/api/v1/auth/me")
            
            assert response.status_code == 401
        
        @pytest.mark.asyncio
        async def test_get_current_user_invalid_token(self, async_client):
            """测试无效Token"""
            response = await async_client.get(
                "/api/v1/auth/me",
                headers={"Authorization": "Bearer invalidtoken"}
            )
            
            assert response.status_code == 401
    
    class TestRefreshToken:
        """刷新Token测试"""
        
        @pytest.mark.asyncio
        async def test_refresh_token_success(self, async_client):
            """测试成功刷新Token"""
            # 注册并登录
            await async_client.post(
                "/api/v1/auth/register",
                json={
                    "username": "refreshtest",
                    "email": "refresh@example.com",
                    "password": "password123"
                }
            )
            
            login_response = await async_client.post(
                "/api/v1/auth/login",
                json={
                    "username": "refreshtest",
                    "password": "password123"
                }
            )
            
            token = login_response.json()["data"]["access_token"]
            
            # 刷新Token
            response = await async_client.post(
                "/api/v1/auth/refresh",
                headers={"Authorization": f"Bearer {token}"}
            )
            
            assert response.status_code == 200
            data = response.json()
            assert data["success"] is True
            assert "access_token" in data["data"]
            assert data["data"]["access_token"] != token  # 新Token应该不同

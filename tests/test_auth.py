"""
Authentication Tests
Tests for JWT authentication, login, registration, and authorization
"""

import pytest
from httpx import AsyncClient


class TestAuthentication:
    """Authentication endpoint tests"""

    @pytest.mark.asyncio
    async def test_login_success(self, client: AsyncClient, test_user):
        """Test successful login"""
        response = await client.post(
            "/auth/login", data={"username": "testuser", "password": "testpassword123"}
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"

    @pytest.mark.asyncio
    async def test_login_wrong_password(self, client: AsyncClient, test_user):
        """Test login with wrong password"""
        response = await client.post(
            "/auth/login", data={"username": "testuser", "password": "wrongpassword"}
        )
        assert response.status_code == 401
        assert "Incorrect username or password" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_login_nonexistent_user(self, client: AsyncClient):
        """Test login with nonexistent user"""
        response = await client.post(
            "/auth/login", data={"username": "nonexistent", "password": "password123"}
        )
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_register_new_user(self, client: AsyncClient):
        """Test new user registration"""
        response = await client.post(
            "/auth/register",
            json={
                "username": "newuser",
                "email": "newuser@example.com",
                "password": "newpassword123",
                "full_name": "New User",
                "role": "viewer",
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["username"] == "newuser"
        assert data["email"] == "newuser@example.com"

    @pytest.mark.asyncio
    async def test_register_duplicate_username(self, client: AsyncClient, test_user):
        """Test registration with duplicate username"""
        response = await client.post(
            "/auth/register",
            json={
                "username": "testuser",
                "email": "different@example.com",
                "password": "password123",
                "role": "viewer",
            },
        )
        assert response.status_code == 400
        assert "already registered" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_register_duplicate_email(self, client: AsyncClient, test_user):
        """Test registration with duplicate email"""
        response = await client.post(
            "/auth/register",
            json={
                "username": "differentuser",
                "email": "test@example.com",
                "password": "password123",
                "role": "viewer",
            },
        )
        assert response.status_code == 400
        assert "already registered" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_get_current_user(self, client: AsyncClient, auth_headers: dict):
        """Test get current user info"""
        response = await client.get("/auth/me", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["username"] == "testuser"
        assert data["email"] == "test@example.com"

    @pytest.mark.asyncio
    async def test_get_current_user_unauthorized(self, client: AsyncClient):
        """Test get current user without token"""
        response = await client.get("/auth/me")
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_logout(self, client: AsyncClient, auth_headers: dict):
        """Test logout"""
        response = await client.post("/auth/logout", headers=auth_headers)
        assert response.status_code == 200
        assert "logged out" in response.json()["message"]

    @pytest.mark.asyncio
    async def test_change_password(self, client: AsyncClient, auth_headers: dict):
        """Test password change"""
        response = await client.post(
            "/auth/change-password",
            headers=auth_headers,
            json={"old_password": "testpassword123", "new_password": "newpassword456"},
        )
        assert response.status_code == 200

        # Verify new password works
        response = await client.post(
            "/auth/login", data={"username": "testuser", "password": "newpassword456"}
        )
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_change_password_wrong_old(self, client: AsyncClient, auth_headers: dict):
        """Test password change with wrong old password"""
        response = await client.post(
            "/auth/change-password",
            headers=auth_headers,
            json={"old_password": "wrongpassword", "new_password": "newpassword456"},
        )
        assert response.status_code == 400


class TestAuthorization:
    """Authorization and role-based access tests"""

    @pytest.mark.asyncio
    async def test_admin_create_user(self, client: AsyncClient, admin_headers: dict):
        """Test admin can create users"""
        response = await client.post(
            "/auth/admin/create-user",
            headers=admin_headers,
            json={
                "username": "newadminuser",
                "email": "newadmin@example.com",
                "password": "password123",
                "role": "auditor",
                "full_name": "New Admin",
            },
        )
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_regular_user_cannot_create_users(self, client: AsyncClient, auth_headers: dict):
        """Test regular user cannot create users"""
        response = await client.post(
            "/auth/admin/create-user",
            headers=auth_headers,
            json={
                "username": "someuser",
                "email": "some@example.com",
                "password": "password123",
                "role": "auditor",
            },
        )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_unauthenticated_access_denied(self, client: AsyncClient):
        """Test unauthenticated access is denied"""
        protected_endpoints = [
            "/auth/me",
            "/auth/logout",
            "/auth/change-password",
        ]
        for endpoint in protected_endpoints:
            response = await client.get(endpoint)
            assert response.status_code == 401

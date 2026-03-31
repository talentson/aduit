"""
用户服务单元测试
"""

import pytest
from unittest.mock import Mock, AsyncMock
from datetime import datetime

from app.services.impl import UserService
from app.domain.entities import User, UserRole
from app.core.exceptions import (
    ValidationException,
    AuthenticationException,
    ConflictException,
    NotFoundException
)


@pytest.fixture
def mock_user_repo():
    """模拟用户仓储"""
    return Mock()


@pytest.fixture
def user_service(mock_user_repo):
    """用户服务实例"""
    return UserService(mock_user_repo)


@pytest.fixture
def sample_user():
    """示例用户实体"""
    return User(
        id=1,
        username="testuser",
        email="test@example.com",
        hashed_password="$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewKyNiAYMyzJ/I1K",  # hashed 'password123'
        role=UserRole.VIEWER,
        is_active=True,
        is_superuser=False,
        created_at=datetime.now(),
        updated_at=datetime.now()
    )


class TestUserService:
    """用户服务测试类"""
    
    class TestRegister:
        """用户注册测试"""
        
        @pytest.mark.asyncio
        async def test_register_success(self, user_service, mock_user_repo, sample_user):
            """测试成功注册"""
            # 设置模拟
            mock_user_repo.username_exists = AsyncMock(return_value=False)
            mock_user_repo.email_exists = AsyncMock(return_value=False)
            mock_user_repo.create = AsyncMock(return_value=sample_user)
            
            # 执行
            result = await user_service.register(
                username="testuser",
                email="test@example.com",
                password="password123"
            )
            
            # 验证
            assert result.username == "testuser"
            assert result.email == "test@example.com"
            mock_user_repo.create.assert_called_once()
        
        @pytest.mark.asyncio
        async def test_register_username_too_short(self, user_service):
            """测试用户名太短"""
            with pytest.raises(ValidationException) as exc_info:
                await user_service.register(
                    username="ab",
                    email="test@example.com",
                    password="password123"
                )
            assert "用户名至少需要3个字符" in str(exc_info.value)
        
        @pytest.mark.asyncio
        async def test_register_invalid_username(self, user_service):
            """测试无效用户名"""
            with pytest.raises(ValidationException) as exc_info:
                await user_service.register(
                    username="test@user",
                    email="test@example.com",
                    password="password123"
                )
            assert "只能包含字母、数字和下划线" in str(exc_info.value)
        
        @pytest.mark.asyncio
        async def test_register_invalid_email(self, user_service):
            """测试无效邮箱"""
            with pytest.raises(ValidationException) as exc_info:
                await user_service.register(
                    username="testuser",
                    email="invalid-email",
                    password="password123"
                )
            assert "邮箱格式不正确" in str(exc_info.value)
        
        @pytest.mark.asyncio
        async def test_register_weak_password(self, user_service):
            """测试弱密码"""
            with pytest.raises(ValidationException) as exc_info:
                await user_service.register(
                    username="testuser",
                    email="test@example.com",
                    password="12345"
                )
            assert "密码至少需要6个字符" in str(exc_info.value)
        
        @pytest.mark.asyncio
        async def test_register_duplicate_username(self, user_service, mock_user_repo):
            """测试重复用户名"""
            mock_user_repo.username_exists = AsyncMock(return_value=True)
            
            with pytest.raises(ConflictException) as exc_info:
                await user_service.register(
                    username="existinguser",
                    email="test@example.com",
                    password="password123"
                )
            assert "已被使用" in str(exc_info.value)
        
        @pytest.mark.asyncio
        async def test_register_duplicate_email(self, user_service, mock_user_repo):
            """测试重复邮箱"""
            mock_user_repo.username_exists = AsyncMock(return_value=False)
            mock_user_repo.email_exists = AsyncMock(return_value=True)
            
            with pytest.raises(ConflictException) as exc_info:
                await user_service.register(
                    username="testuser",
                    email="existing@example.com",
                    password="password123"
                )
            assert "已被注册" in str(exc_info.value)
    
    class TestAuthenticate:
        """用户认证测试"""
        
        @pytest.mark.asyncio
        async def test_authenticate_success(self, user_service, mock_user_repo, sample_user):
            """测试成功认证"""
            # 设置模拟 - 使用正确的bcrypt哈希
            sample_user.hashed_password = user_service._hash_password("password123")
            mock_user_repo.get_by_username = AsyncMock(return_value=sample_user)
            mock_user_repo.update = AsyncMock(return_value=sample_user)
            
            # 执行
            result = await user_service.authenticate("testuser", "password123")
            
            # 验证
            assert result is not None
            assert result.username == "testuser"
            mock_user_repo.update.assert_called_once()
        
        @pytest.mark.asyncio
        async def test_authenticate_user_not_found(self, user_service, mock_user_repo):
            """测试用户不存在"""
            mock_user_repo.get_by_username = AsyncMock(return_value=None)
            
            with pytest.raises(AuthenticationException) as exc_info:
                await user_service.authenticate("nonexistent", "password123")
            assert "用户名或密码错误" in str(exc_info.value)
        
        @pytest.mark.asyncio
        async def test_authenticate_wrong_password(self, user_service, mock_user_repo, sample_user):
            """测试密码错误"""
            mock_user_repo.get_by_username = AsyncMock(return_value=sample_user)
            
            with pytest.raises(AuthenticationException) as exc_info:
                await user_service.authenticate("testuser", "wrongpassword")
            assert "用户名或密码错误" in str(exc_info.value)
        
        @pytest.mark.asyncio
        async def test_authenticate_inactive_user(self, user_service, mock_user_repo, sample_user):
            """测试停用用户"""
            sample_user.is_active = False
            mock_user_repo.get_by_username = AsyncMock(return_value=sample_user)
            
            with pytest.raises(AuthenticationException) as exc_info:
                await user_service.authenticate("testuser", "password123")
            assert "已被停用" in str(exc_info.value)
        
        @pytest.mark.asyncio
        async def test_authenticate_empty_credentials(self, user_service):
            """测试空凭证"""
            with pytest.raises(ValidationException) as exc_info:
                await user_service.authenticate("", "password123")
            assert "不能为空" in str(exc_info.value)
    
    class TestGetUser:
        """获取用户测试"""
        
        @pytest.mark.asyncio
        async def test_get_user_by_id_success(self, user_service, mock_user_repo, sample_user):
            """测试根据ID获取用户成功"""
            mock_user_repo.get_by_id = AsyncMock(return_value=sample_user)
            
            result = await user_service.get_user_by_id(1)
            
            assert result is not None
            assert result.id == 1
            assert result.username == "testuser"
        
        @pytest.mark.asyncio
        async def test_get_user_by_id_not_found(self, user_service, mock_user_repo):
            """测试用户不存在"""
            mock_user_repo.get_by_id = AsyncMock(return_value=None)
            
            with pytest.raises(NotFoundException) as exc_info:
                await user_service.get_user_by_id(999)
            assert "不存在" in str(exc_info.value)
        
        @pytest.mark.asyncio
        async def test_get_user_by_username(self, user_service, mock_user_repo, sample_user):
            """测试根据用户名获取用户"""
            mock_user_repo.get_by_username = AsyncMock(return_value=sample_user)
            
            result = await user_service.get_user_by_username("testuser")
            
            assert result is not None
            assert result.username == "testuser"
    
    class TestUpdateUser:
        """更新用户测试"""
        
        @pytest.mark.asyncio
        async def test_update_user_success(self, user_service, mock_user_repo, sample_user):
            """测试成功更新用户"""
            mock_user_repo.get_by_id = AsyncMock(return_value=sample_user)
            mock_user_repo.update = AsyncMock(return_value=sample_user)
            
            result = await user_service.update_user(1, email="newemail@example.com")
            
            assert result is not None
            mock_user_repo.update.assert_called_once()
        
        @pytest.mark.asyncio
        async def test_update_user_not_found(self, user_service, mock_user_repo):
            """测试用户不存在"""
            mock_user_repo.get_by_id = AsyncMock(return_value=None)
            
            with pytest.raises(NotFoundException) as exc_info:
                await user_service.update_user(999, email="new@example.com")
            assert "不存在" in str(exc_info.value)
    
    class TestChangePassword:
        """修改密码测试"""
        
        @pytest.mark.asyncio
        async def test_change_password_success(self, user_service, mock_user_repo, sample_user):
            """测试成功修改密码"""
            sample_user.hashed_password = user_service._hash_password("oldpassword")
            mock_user_repo.get_by_id = AsyncMock(return_value=sample_user)
            mock_user_repo.update = AsyncMock(return_value=sample_user)
            
            result = await user_service.change_password(1, "oldpassword", "newpassword123")
            
            assert result is True
            mock_user_repo.update.assert_called_once()
        
        @pytest.mark.asyncio
        async def test_change_password_wrong_old_password(self, user_service, mock_user_repo, sample_user):
            """测试旧密码错误"""
            mock_user_repo.get_by_id = AsyncMock(return_value=sample_user)
            
            with pytest.raises(AuthenticationException) as exc_info:
                await user_service.change_password(1, "wrongpassword", "newpassword123")
            assert "旧密码错误" in str(exc_info.value)
    
    class TestDeactivateUser:
        """停用用户测试"""
        
        @pytest.mark.asyncio
        async def test_deactivate_user_success(self, user_service, mock_user_repo, sample_user):
            """测试成功停用用户"""
            mock_user_repo.get_by_id = AsyncMock(return_value=sample_user)
            mock_user_repo.update = AsyncMock(return_value=sample_user)
            
            result = await user_service.deactivate_user(1)
            
            assert result is True
            assert sample_user.is_active is False
        
        @pytest.mark.asyncio
        async def test_deactivate_user_not_found(self, user_service, mock_user_repo):
            """测试用户不存在"""
            mock_user_repo.get_by_id = AsyncMock(return_value=None)
            
            with pytest.raises(NotFoundException) as exc_info:
                await user_service.deactivate_user(999)
            assert "不存在" in str(exc_info.value)
    
    class TestListUsers:
        """用户列表测试"""
        
        @pytest.mark.asyncio
        async def test_list_users(self, user_service, mock_user_repo, sample_user):
            """测试获取用户列表"""
            mock_user_repo.get_all = AsyncMock(return_value=[sample_user, sample_user])
            
            result = await user_service.list_users(skip=0, limit=10)
            
            assert len(result) == 2
            mock_user_repo.get_all.assert_called_once_with(skip=0, limit=10)

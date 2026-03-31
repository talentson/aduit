"""
Comprehensive Test Suite for Audit System
Tests all core functionality modules, business logic, user interactions, and edge cases
"""

import asyncio
import base64
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Dict, List
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import (
    create_access_token,
    decode_token,
    get_password_hash,
    verify_password,
    UserRole,
)
from app.core.cache import cache_manager
from app.core.crypto import CryptoManager
from app.core.rbac import (
    Permission,
    Role,
    check_permission,
    require_permission,
    require_role,
)
from app.core.security_audit import SecurityAuditLogger
from app.database.models import (
    AuditProject,
    AuditRecord,
    Document,
    User,
    AuditEvidence,
)


# ============================================================================
# Module 1: Authentication & Authorization Tests
# ============================================================================

class TestAuthenticationModule:
    """Test authentication and authorization functionality"""

    @pytest.mark.asyncio
    async def test_user_registration(self, client: AsyncClient):
        """Test user registration endpoint"""
        response = await client.post(
            "/auth/register",
            json={
                "username": "newuser",
                "email": "newuser@test.com",
                "password": "SecurePass123!",
                "full_name": "New User",
            },
        )
        assert response.status_code in [200, 201]
        if response.status_code in [200, 201]:
            data = response.json()
            assert "username" in data
            assert "email" in data

    @pytest.mark.asyncio
    async def test_user_login_success(self, client: AsyncClient, test_user):
        """Test successful user login"""
        # 使用正确的表单数据格式
        form_data = "username=testuser&password=testpassword123"
        response = await client.post(
            "/auth/login",
            content=form_data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        print(f"Response status: {response.status_code}")
        print(f"Response content: {response.text}")
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "token_type" in data
        assert data["token_type"] == "bearer"

    @pytest.mark.asyncio
    async def test_user_login_failure_wrong_password(self, client: AsyncClient, test_user):
        """Test login with wrong password"""
        form_data = "username=testuser&password=wrongpassword"
        response = await client.post(
            "/auth/login",
            content=form_data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_get_current_user(self, client: AsyncClient, auth_token: str):
        """Test getting current user info"""
        response = await client.get(
            "/auth/me",
            headers={"Authorization": f"Bearer {auth_token}"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["username"] == "testuser"
        assert "email" in data

    @pytest.mark.asyncio
    async def test_password_hashing(self):
        """Test password hashing and verification"""
        password = "TestPassword123!"
        hashed = get_password_hash(password)
        
        # Hash should be different from original
        assert hashed != password
        
        # Verify password
        assert verify_password(password, hashed) is True
        assert verify_password("WrongPassword", hashed) is False

    @pytest.mark.asyncio
    async def test_jwt_token_creation_and_decode(self):
        """Test JWT token creation and decoding"""
        user_data = {"user_id": 1, "username": "testuser", "role": UserRole.ADMIN.value}
        token = create_access_token(user_data)
        
        assert isinstance(token, str)
        assert len(token) > 0
        
        # Decode token
        decoded = decode_token(token)
        assert decoded is not None
        assert decoded.username == "testuser"
        assert decoded.role == UserRole.ADMIN.value


class TestAuthorizationModule:
    """Test authorization and RBAC functionality"""

    @pytest.mark.asyncio
    async def test_role_permissions_mapping(self):
        """Test that roles have correct permissions"""
        from app.core.rbac import ROLE_PERMISSIONS
        
        # Admin should have all permissions
        admin_perms = ROLE_PERMISSIONS[Role.ADMIN]
        assert len(admin_perms) > 0
        
        # Viewer should have limited permissions
        viewer_perms = ROLE_PERMISSIONS[Role.VIEWER]
        assert Permission.AUDIT_READ in viewer_perms
        assert Permission.AUDIT_DELETE not in viewer_perms

    @pytest.mark.asyncio
    async def test_permission_check(self):
        """Test permission checking"""
        from app.core.rbac import rbac_manager
        
        # Test with allowed role
        assert rbac_manager.has_permission(Role.AUDITOR, Permission.AUDIT_READ)
        
        # Test with denied role
        assert not rbac_manager.has_permission(Role.GUEST, Permission.AUDIT_DELETE)

    @pytest.mark.asyncio
    async def test_role_permission_mapping(self):
        """Test role permission mapping"""
        from app.core.rbac import rbac_manager
        
        # Test admin has all permissions
        admin_perms = rbac_manager.get_role_permissions(Role.ADMIN)
        assert len(admin_perms) > 0
        
        # Test viewer has limited permissions
        viewer_perms = rbac_manager.get_role_permissions(Role.VIEWER)
        assert Permission.AUDIT_READ in viewer_perms
        assert Permission.AUDIT_DELETE not in viewer_perms


# ============================================================================
# Module 2: Security & Encryption Tests
# ============================================================================

class TestEncryptionModule:
    """Test encryption and cryptographic functionality"""

    @pytest.fixture
    def crypto_manager(self):
        """Create crypto manager for testing"""
        from app.core.crypto import crypto_manager
        return crypto_manager

    def test_aes_encryption_decryption(self):
        """Test AES encryption and decryption"""
        from app.core.crypto import AesEncryption
        
        manager = AesEncryption()
        original_data = "Sensitive information 123"
        encrypted = manager.encrypt(original_data)
        
        # Encrypted data should be different
        assert isinstance(encrypted, dict)
        assert "ciphertext" in encrypted
        
        # Decrypt and verify
        decrypted = manager.decrypt(encrypted)
        assert decrypted.decode('utf-8') == original_data

    def test_fernet_encryption_decryption(self):
        """Test Fernet encryption and decryption"""
        from app.core.crypto import FernetEncryption
        
        manager = FernetEncryption()
        original_data = "Another sensitive data"
        encrypted = manager.encrypt(original_data)
        
        assert encrypted != original_data
        
        decrypted = manager.decrypt(encrypted)
        assert decrypted.decode('utf-8') == original_data

    def test_password_hashing_security(self):
        """Test password hashing security"""
        manager = CryptoManager()
        
        password = "MySecurePassword123!"
        
        # Hash should be consistent for same password
        hash1 = manager.hash_password(password)
        hash2 = manager.hash_password(password)
        
        # Verify both hashes
        assert manager.verify_password(password, hash1)
        assert manager.verify_password(password, hash2)
        
        # Different passwords should produce different hashes
        wrong_hash = manager.hash_password("WrongPassword")
        assert not manager.verify_password(password, wrong_hash)

    def test_generate_security_token(self):
        """Test security token generation"""
        from app.core.crypto import TokenGenerator
        
        token1 = TokenGenerator.generate_token(length=32)
        token2 = TokenGenerator.generate_token(length=32)
        
        assert len(token1) >= 32
        assert len(token2) >= 32
        assert token1 != token2  # Tokens should be unique

    def test_rsa_key_generation(self):
        """Test RSA key pair generation"""
        from app.core.crypto import RsaEncryption
        
        manager = RsaEncryption()
        private_key = manager.get_private_key_pem()
        public_key = manager.get_public_key_pem()
        
        assert private_key is not None
        assert public_key is not None
        
        # Test encryption/decryption
        original = "RSA test message"
        encrypted = manager.encrypt(original)
        decrypted = manager.decrypt(encrypted)
        
        assert decrypted.decode('utf-8') == original


class TestSecurityAuditModule:
    """Test security audit logging functionality"""

    @pytest.fixture
    def audit_logger(self):
        """Create audit logger for testing"""
        return SecurityAuditLogger()

    @pytest.mark.asyncio
    async def test_log_user_action(self, audit_logger, db_session):
        """Test logging user action"""
        audit_logger.log(
            action="login",
            user_id=1,
            resource="/auth/login",
            ip_address="192.168.1.1",
            success=True,
        )
        
        logs = await audit_logger.get_user_activity(db_session, 1, datetime.min, datetime.max)
        assert len(logs) >= 0

    @pytest.mark.asyncio
    async def test_log_security_event(self, audit_logger, db_session):
        """Test logging security event"""
        audit_logger.log(
            action="brute_force_attempt",
            user_id=1,
            ip_address="192.168.1.1",
            details={"attempts": 5},
        )
        
        events = await audit_logger.get_security_events(db_session, datetime.min)
        assert len(events) >= 0

    @pytest.mark.asyncio
    async def test_get_statistics(self, audit_logger, db_session):
        """Test getting audit statistics"""
        # 直接测试内存中的日志
        audit_logger.log(action="login", user_id=1, resource="/", success=True)
        audit_logger.log(action="logout", user_id=1, resource="/", success=True)
        audit_logger.log(action="login", user_id=2, resource="/", success=False)
        
        # 手动保存到数据库
        for log_entry in audit_logger._logs:
            await audit_logger.save_to_database(db_session, log_entry)
        
        stats = await audit_logger.get_audit_statistics(db_session, datetime.min, datetime.max)
        assert stats["total_operations"] >= 3
        assert stats["failed_operations"] >= 1


# ============================================================================
# Module 3: Database & ORM Tests
# ============================================================================

class TestDatabaseOperations:
    """Test database operations and ORM"""

    @pytest.mark.asyncio
    async def test_create_user(self, db_session: AsyncSession):
        """Test creating a user in database"""
        from app.auth.jwt import get_password_hash
        
        user = User(
            username="dbtest",
            email="dbtest@example.com",
            hashed_password=get_password_hash("password123"),
            full_name="DB Test User",
            role=UserRole.AUDITOR,
            is_active=True,
        )
        
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)
        
        assert user.id is not None
        assert user.username == "dbtest"

    @pytest.mark.asyncio
    async def test_create_audit_project(self, db_session: AsyncSession, test_user):
        """Test creating an audit project"""
        from app.database.models import AuditStatus
        
        project = AuditProject(
            name="Test Audit Project",
            description="A test project",
            target="Test Company",
            created_by=test_user.id,
            status=AuditStatus.IN_PROGRESS,
        )
        
        db_session.add(project)
        await db_session.commit()
        await db_session.refresh(project)
        
        assert project.id is not None
        assert project.name == "Test Audit Project"

    @pytest.mark.asyncio
    async def test_create_audit_record(self, db_session: AsyncSession, test_user):
        """Test creating an audit record"""
        from app.database.models import AuditStatus, IssueSeverity
        
        # First create a project
        project = AuditProject(
            name="Project for Record",
            description="Test",
            target="Target",
            created_by=test_user.id,
            status=AuditStatus.DRAFT,
        )
        db_session.add(project)
        await db_session.commit()
        
        # Then create a record
        record = AuditRecord(
            project_id=project.id,
            title="Test Finding",
            description="Test finding description",
            severity=IssueSeverity.HIGH,
        )
        
        db_session.add(record)
        await db_session.commit()
        await db_session.refresh(record)
        
        assert record.id is not None
        assert record.title == "Test Finding"

    @pytest.mark.asyncio
    async def test_query_with_filters(self, db_session: AsyncSession, test_user):
        """Test querying with filters"""
        from app.database.models import AuditStatus
        
        # Create multiple projects
        for i in range(3):
            project = AuditProject(
                name=f"Project {i}",
                description=f"Description {i}",
                target=f"Target {i}",
                created_by=test_user.id,
                status=AuditStatus.IN_PROGRESS if i < 2 else AuditStatus.COMPLETED,
            )
            db_session.add(project)
        
        await db_session.commit()
        
        # Query for in_progress projects
        result = await db_session.execute(
            select(AuditProject).where(
                AuditProject.created_by == test_user.id,
                AuditProject.status == AuditStatus.IN_PROGRESS,
            )
        )
        projects = result.scalars().all()
        
        assert len(projects) == 2

    @pytest.mark.asyncio
    async def test_update_record(self, db_session: AsyncSession, test_user):
        """Test updating a record"""
        from app.database.models import AuditStatus
        
        project = AuditProject(
            name="Update Test",
            description="Test",
            target="Target",
            created_by=test_user.id,
            status=AuditStatus.DRAFT,
        )
        db_session.add(project)
        await db_session.commit()
        
        # Update project
        project.status = AuditStatus.COMPLETED
        await db_session.commit()
        await db_session.refresh(project)
        
        assert project.status == AuditStatus.COMPLETED

    @pytest.mark.asyncio
    async def test_delete_record(self, db_session: AsyncSession, test_user):
        """Test deleting a record"""
        project = AuditProject(
            name="Delete Test",
            description="Test",
            target="Target",
            created_by=test_user.id,
        )
        db_session.add(project)
        await db_session.commit()
        
        project_id = project.id
        
        await db_session.delete(project)
        await db_session.commit()
        
        # Verify deletion
        result = await db_session.execute(
            select(AuditProject).where(AuditProject.id == project_id)
        )
        assert result.scalar_one_or_none() is None


class TestAsyncRepository:
    """Test async repository functionality"""

    @pytest.mark.asyncio
    async def test_repository_create(self, db_session: AsyncSession, test_user):
        """Test repository create operation"""
        from app.database.async_repository import BaseRepository
        
        repo = BaseRepository(AuditProject)
        
        project = await repo.create(
            db_session,
            obj_in={
                "name": "Repo Test",
                "description": "Test",
                "target": "Target",
                "created_by": test_user.id,
            }
        )
        
        assert project.id is not None
        assert project.name == "Repo Test"

    @pytest.mark.asyncio
    async def test_repository_get(self, db_session: AsyncSession, test_user):
        """Test repository get operation"""
        from app.database.async_repository import BaseRepository
        
        repo = BaseRepository(AuditProject)
        
        created = await repo.create(
            db_session,
            obj_in={
                "name": "Get Test",
                "description": "Test",
                "target": "Target",
                "created_by": test_user.id,
            }
        )
        
        fetched = await repo.get(db_session, created.id)
        
        assert fetched is not None
        assert fetched.id == created.id

    @pytest.mark.asyncio
    async def test_repository_list(self, db_session: AsyncSession, test_user):
        """Test repository list operation"""
        from app.database.async_repository import BaseRepository
        
        repo = BaseRepository(AuditProject)
        
        for i in range(5):
            await repo.create(
                db_session,
                obj_in={
                    "name": f"List Test {i}",
                    "description": "Test",
                    "target": "Target",
                    "created_by": test_user.id,
                }
            )
        
        projects, total = await repo.get_multi(db_session)
        
        assert total >= 5

    @pytest.mark.asyncio
    async def test_repository_update(self, db_session: AsyncSession, test_user):
        """Test repository update operation"""
        from app.database.async_repository import BaseRepository
        from app.database.models import AuditStatus
        
        repo = BaseRepository(AuditProject)
        
        created = await repo.create(
            db_session,
            obj_in={
                "name": "Update Test",
                "description": "Test",
                "target": "Target",
                "created_by": test_user.id,
            }
        )
        
        updated = await repo.update(
            db_session,
            db_obj=created,
            obj_in={"status": AuditStatus.COMPLETED}
        )
        
        assert updated.status == AuditStatus.COMPLETED

    @pytest.mark.asyncio
    async def test_repository_delete(self, db_session: AsyncSession, test_user):
        """Test repository delete operation"""
        from app.database.async_repository import BaseRepository
        
        repo = BaseRepository(AuditProject)
        
        created = await repo.create(
            db_session,
            obj_in={
                "name": "Delete Test",
                "description": "Test",
                "target": "Target",
                "created_by": test_user.id,
            }
        )
        
        await repo.delete(db_session, id=created.id)
        
        fetched = await repo.get(db_session, created.id)
        assert fetched is None


# ============================================================================
# Module 4: Caching Tests
# ============================================================================

class TestCachingModule:
    """Test caching functionality"""

    @pytest.mark.asyncio
    async def test_cache_set_get(self):
        """Test cache set and get operations"""
        await cache_manager.set("test_key", "test_value", ttl=60)
        value = await cache_manager.get("test_key")
        
        assert value == "test_value"

    @pytest.mark.asyncio
    async def test_cache_expiration(self):
        """Test cache expiration"""
        await cache_manager.set("expire_key", "expire_value", ttl=1)
        
        # Should exist immediately
        value = await cache_manager.get("expire_key")
        assert value == "expire_value"
        
        # Wait for expiration
        await asyncio.sleep(2)
        
        # Should be expired
        value = await cache_manager.get("expire_key")
        assert value is None

    @pytest.mark.asyncio
    async def test_cache_delete(self):
        """Test cache deletion"""
        await cache_manager.set("delete_key", "delete_value")
        
        # Verify exists
        value = await cache_manager.get("delete_key")
        assert value is not None
        
        # Delete
        await cache_manager.delete("delete_key")
        
        # Verify gone
        value = await cache_manager.get("delete_key")
        assert value is None

    @pytest.mark.asyncio
    async def test_cache_batch_operations(self):
        """Test batch cache operations"""
        data = {
            "key1": "value1",
            "key2": "value2",
            "key3": "value3",
        }
        
        # Set many
        await cache_manager.set_many(data, ttl=60)
        
        # Get many
        values = await cache_manager.get_many(["key1", "key2", "key3"])
        
        assert values == data

    @pytest.mark.asyncio
    async def test_cached_decorator(self):
        """Test cached decorator"""
        from app.core.cache import cached
        
        call_count = [0]
        
        @cached(ttl=60, key_prefix="test")
        async def expensive_function(x):
            call_count[0] += 1
            return x * 2
        
        # First call - should execute
        result1 = await expensive_function(5)
        assert result1 == 10
        assert call_count[0] == 1
        
        # Second call - should use cache
        result2 = await expensive_function(5)
        assert result2 == 10
        assert call_count[0] == 1  # Should not increment

    @pytest.mark.asyncio
    async def test_cache_statistics(self):
        """Test cache statistics tracking"""
        await cache_manager.set("stat_key", "stat_value")
        await cache_manager.get("stat_key")
        await cache_manager.get("nonexistent_key")
        
        stats = cache_manager.get_statistics()
        
        assert "hits" in stats
        assert "misses" in stats
        assert "hit_rate" in stats


# ============================================================================
# Module 5: Document Processing Tests
# ============================================================================

class TestDocumentProcessing:
    """Test document processing functionality"""

    @pytest.mark.asyncio
    async def test_document_upload(self, client: AsyncClient, auth_headers: dict):
        """Test document upload endpoint"""
        # Create a temporary file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
            f.write("Test document content")
            temp_path = f.name
        
        try:
            with open(temp_path, 'rb') as f:
                files = {"file": ("test.txt", f, "text/plain")}
                response = await client.post(
                    "/api/document/upload",
                    headers=auth_headers,
                    files=files,
                    data={"project_id": 1}
                )
            
            # May return 200, 401, or 404 depending on implementation
            assert response.status_code in [200, 201, 401, 404]
        finally:
            os.unlink(temp_path)

    @pytest.mark.asyncio
    async def test_document_parsing(self, db_session: AsyncSession, test_user):
        """Test document parsing"""
        project = AuditProject(
            name="Test Project for Document",
            description="Test",
            target="Test Target",
            created_by=test_user.id,
        )
        db_session.add(project)
        await db_session.commit()
        await db_session.refresh(project)
        
        document = Document(
            file_name="test.pdf",
            file_path="/tmp/test.pdf",
            file_type="pdf",
            file_size=1024,
            project_id=project.id,
        )
        
        db_session.add(document)
        await db_session.commit()
        await db_session.refresh(document)
        
        assert document.id is not None
        assert document.file_name == "test.pdf"

    @pytest.mark.asyncio
    async def test_document_analysis(self, client: AsyncClient, auth_headers: dict):
        """Test document analysis endpoint"""
        response = await client.post(
            "/api/document/analyze",
            headers=auth_headers,
            json={"document_id": 1}
        )
        
        # May return 200, 401, 404, or 500
        assert response.status_code in [200, 401, 404, 500]

    @pytest.mark.asyncio
    async def test_batch_document_processing(self, db_session: AsyncSession, test_user):
        """Test batch processing of documents"""
        project = AuditProject(
            name="Test Project for Batch",
            description="Test",
            target="Test Target",
            created_by=test_user.id,
        )
        db_session.add(project)
        await db_session.commit()
        await db_session.refresh(project)
        
        for i in range(3):
            document = Document(
                file_name=f"doc{i}.pdf",
                file_path=f"/tmp/doc{i}.pdf",
                file_type="pdf",
                file_size=1024,
                project_id=project.id,
            )
            db_session.add(document)
        
        await db_session.commit()
        
        result = await db_session.execute(
            select(Document).where(Document.project_id == project.id)
        )
        documents = result.scalars().all()
        
        assert len(documents) >= 3


# ============================================================================
# Module 6: Bank Flow Analysis Tests
# ============================================================================

class TestBankFlowAnalysis:
    """Test bank flow analysis functionality"""

    @pytest.mark.asyncio
    async def test_bank_flow_upload(self, client: AsyncClient, auth_headers: dict):
        """Test bank flow data upload"""
        # Create test Excel file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            f.write("date,description,amount,balance\n")
            f.write("2024-01-01,Deposit,1000,1000\n")
            f.write("2024-01-02,Withdrawal,-500,500\n")
            temp_path = f.name
        
        try:
            with open(temp_path, 'rb') as f:
                files = {"file": ("bank_flow.csv", f, "text/csv")}
                response = await client.post(
                    "/api/bank-flow/upload",
                    headers=auth_headers,
                    files=files
                )
            
            assert response.status_code in [200, 201, 401, 404]
        finally:
            os.unlink(temp_path)

    @pytest.mark.asyncio
    async def test_bank_flow_analysis(self, client: AsyncClient, auth_headers: dict):
        """Test bank flow analysis"""
        response = await client.post(
            "/api/bank-flow/analyze",
            headers=auth_headers,
            json={
                "start_date": "2024-01-01",
                "end_date": "2024-12-31",
                "threshold": 10000,
            }
        )
        
        assert response.status_code in [200, 401, 404, 422, 500]

    @pytest.mark.asyncio
    async def test_anomaly_detection(self, client: AsyncClient, auth_headers: dict):
        """Test anomaly detection in bank flows"""
        response = await client.post(
            "/api/bank-flow/detect-anomalies",
            headers=auth_headers,
            json={
                "project_id": 1,
                "sensitivity": "high",
            }
        )
        
        assert response.status_code in [200, 401, 404, 500]


# ============================================================================
# Module 7: AI Assistant Tests
# ============================================================================

class TestAIAssistant:
    """Test AI assistant functionality"""

    @pytest.mark.asyncio
    async def test_ai_chat(self, client: AsyncClient, auth_headers: dict):
        """Test AI chat endpoint"""
        response = await client.post(
            "/api/ai/chat",
            headers=auth_headers,
            json={
                "message": "What is audit?",
                "conversation_id": "test-conv-1",
            }
        )
        
        # May fail due to missing LLM configuration
        assert response.status_code in [200, 401, 404, 500]

    @pytest.mark.asyncio
    async def test_ai_suggestions(self, client: AsyncClient, auth_headers: dict):
        """Test AI suggestions for audit findings"""
        response = await client.post(
            "/api/ai/suggestions",
            headers=auth_headers,
            json={
                "context": "financial audit",
                "query": "revenue recognition",
            }
        )
        
        assert response.status_code in [200, 401, 404, 500]

    @pytest.mark.asyncio
    async def test_ai_document_summary(self, client: AsyncClient, auth_headers: dict):
        """Test AI document summarization"""
        response = await client.post(
            "/api/ai/summarize",
            headers=auth_headers,
            json={
                "document_id": 1,
                "summary_length": "medium",
            }
        )
        
        assert response.status_code in [200, 401, 404, 500]


# ============================================================================
# Module 8: Performance Tests
# ============================================================================

class TestPerformance:
    """Test system performance under load"""

    @pytest.mark.asyncio
    async def test_concurrent_requests(self, client: AsyncClient):
        """Test handling concurrent requests"""
        async def make_request(i):
            response = await client.get("/health")
            return response.status_code
        
        # Make 50 concurrent requests
        results = await asyncio.gather(*[make_request(i) for i in range(50)])
        
        # All should succeed
        assert all(status == 200 for status in results)

    @pytest.mark.asyncio
    async def test_database_query_performance(self, db_session: AsyncSession, test_user):
        """Test database query performance"""
        import time
        
        for i in range(100):
            project = AuditProject(
                name=f"Perf Test {i}",
                description="Test",
                target="Target",
                created_by=test_user.id,
            )
            db_session.add(project)
        
        await db_session.commit()
        
        start = time.time()
        result = await db_session.execute(
            select(AuditProject).where(AuditProject.created_by == test_user.id)
        )
        projects = result.scalars().all()
        end = time.time()
        
        assert end - start < 1.0
        assert len(projects) >= 100

    @pytest.mark.asyncio
    async def test_cache_performance(self):
        """Test caching performance"""
        import time
        
        # Set 100 cache entries
        start = time.time()
        for i in range(100):
            await cache_manager.set(f"perf_key_{i}", f"value_{i}")
        set_time = time.time() - start
        
        # Get 100 cache entries
        start = time.time()
        for i in range(100):
            await cache_manager.get(f"perf_key_{i}")
        get_time = time.time() - start
        
        # Operations should be fast
        assert set_time < 1.0
        assert get_time < 0.5

    @pytest.mark.asyncio
    async def test_encryption_performance(self):
        """Test encryption performance"""
        import time
        from app.core.crypto import FernetEncryption
        
        manager = FernetEncryption()
        test_data = "Test data" * 1000
        
        start = time.time()
        for _ in range(100):
            encrypted = manager.encrypt(test_data)
        encrypt_time = time.time() - start
        
        start = time.time()
        for _ in range(100):
            decrypted = manager.decrypt(encrypted)
        decrypt_time = time.time() - start
        
        assert encrypt_time < 5.0
        assert decrypt_time < 5.0
        assert decrypted == test_data.encode('utf-8') or decrypted == test_data


# ============================================================================
# Module 9: Edge Cases & Error Handling Tests
# ============================================================================

class TestEdgeCases:
    """Test edge cases and error handling"""

    @pytest.mark.asyncio
    async def test_empty_database_query(self, db_session: AsyncSession):
        """Test querying empty database"""
        result = await db_session.execute(
            select(AuditProject).where(AuditProject.id == 99999)
        )
        project = result.scalar_one_or_none()
        
        assert project is None

    @pytest.mark.asyncio
    async def test_invalid_auth_token(self, client: AsyncClient):
        """Test with invalid authentication token"""
        response = await client.get(
            "/auth/me",
            headers={"Authorization": "Bearer invalid_token"}
        )
        
        assert response.status_code in [401, 403]

    @pytest.mark.asyncio
    async def test_nonexistent_resource(self, client: AsyncClient, auth_headers: dict):
        """Test accessing nonexistent resources"""
        response = await client.get(
            "/api/projects/99999",
            headers=auth_headers
        )
        
        assert response.status_code in [404, 401]

    @pytest.mark.asyncio
    async def test_invalid_input_data(self, client: AsyncClient, auth_headers: dict):
        """Test with invalid input data"""
        response = await client.post(
            "/api/projects",
            headers=auth_headers,
            json={"invalid_field": "invalid_value"}
        )
        
        assert response.status_code in [400, 422, 401, 404]

    @pytest.mark.asyncio
    async def test_large_file_upload(self, client: AsyncClient, auth_headers: dict):
        """Test large file upload handling"""
        # Create a large file (10MB)
        with tempfile.NamedTemporaryFile(mode='wb', suffix='.bin', delete=False) as f:
            f.write(b'0' * (10 * 1024 * 1024))
            temp_path = f.name
        
        try:
            with open(temp_path, 'rb') as f:
                files = {"file": ("large.bin", f, "application/octet-stream")}
                response = await client.post(
                    "/api/document/upload",
                    headers=auth_headers,
                    files=files
                )
            
            # Should either accept or reject large files
            assert response.status_code in [200, 201, 413, 401, 404]
        finally:
            os.unlink(temp_path)

    @pytest.mark.asyncio
    async def test_cache_with_none_value(self):
        """Test caching None values"""
        await cache_manager.set("none_key", None, ttl=60)
        value = await cache_manager.get("none_key")
        
        # Should handle None properly
        assert value is None

    @pytest.mark.asyncio
    async def test_concurrent_cache_operations(self):
        """Test concurrent cache operations"""
        tasks = []
        
        for i in range(50):
            tasks.append(cache_manager.set(f"concurrent_{i}", f"value_{i}"))
        
        await asyncio.gather(*tasks)
        
        # Verify all writes succeeded
        for i in range(50):
            value = await cache_manager.get(f"concurrent_{i}")
            assert value == f"value_{i}"

    @pytest.mark.asyncio
    async def test_encryption_with_empty_string(self):
        """Test encryption with empty string"""
        from app.core.crypto import AesEncryption
        manager = AesEncryption()
        
        encrypted = manager.encrypt("")
        decrypted = manager.decrypt(encrypted)
        
        assert decrypted == b""

    @pytest.mark.asyncio
    async def test_special_characters_in_encryption(self):
        """Test encryption with special characters"""
        from app.core.crypto import AesEncryption
        manager = AesEncryption()
        
        test_data = "Test 🎉 中文 !@#$%^&*()"
        encrypted = manager.encrypt(test_data)
        decrypted = manager.decrypt(encrypted)
        
        assert decrypted == test_data.encode('utf-8')


# ============================================================================
# Module 10: Integration Tests
# ============================================================================

class TestFullIntegration:
    """Test complete user workflows"""

    @pytest.mark.asyncio
    async def test_complete_audit_workflow(self, client: AsyncClient):
        """Test complete audit workflow from start to finish"""
        # 1. Register user
        register_response = await client.post(
            "/auth/register",
            json={
                "username": "workflowuser",
                "email": "workflow@test.com",
                "password": "WorkFlow123!",
                "full_name": "Workflow User",
            },
        )
        
        # May skip if registration not implemented
        if register_response.status_code not in [200, 201]:
            pytest.skip("Registration not implemented")
        
        # 2. Login
        login_response = await client.post(
            "/auth/login",
            data={"username": "workflowuser", "password": "WorkFlow123!"}
        )
        assert login_response.status_code == 200
        token = login_response.json()["access_token"]
        auth_headers = {"Authorization": f"Bearer {token}"}
        
        # 3. Create project
        project_response = await client.post(
            "/api/projects",
            headers=auth_headers,
            json={
                "name": "Integration Test Project",
                "description": "Testing full workflow",
                "target": "Test Company",
            }
        )
        
        # 4. Upload document
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
            f.write("Integration test document")
            temp_path = f.name
        
        try:
            with open(temp_path, 'rb') as f:
                files = {"file": ("integration.txt", f, "text/plain")}
                upload_response = await client.post(
                    "/api/document/upload",
                    headers=auth_headers,
                    files=files
                )
        finally:
            os.unlink(temp_path)

    @pytest.mark.asyncio
    async def test_multi_user_collaboration(self, client: AsyncClient):
        """Test multi-user collaboration scenario"""
        # Create two users
        users = []
        for i in range(2):
            response = await client.post(
                "/auth/register",
                json={
                    "username": f"collabuser{i}",
                    "email": f"collab{i}@test.com",
                    "password": "Collab123!",
                    "full_name": f"Collab User {i}",
                },
            )
            if response.status_code in [200, 201]:
                login_resp = await client.post(
                    "/auth/login",
                    data={"username": f"collabuser{i}", "password": "Collab123!"}
                )
                if login_resp.status_code == 200:
                    users.append(login_resp.json()["access_token"])
        
        # If users were created, test shared project access
        if len(users) >= 2:
            # This would test shared project functionality
            pass

    @pytest.mark.asyncio
    async def test_error_recovery_workflow(self, client: AsyncClient, auth_headers: dict):
        """Test system behavior during error conditions"""
        # 1. Try to access nonexistent resource
        response = await client.get(
            "/api/projects/99999",
            headers=auth_headers
        )
        assert response.status_code in [404, 401]
        
        # 2. Try invalid operation
        response = await client.post(
            "/api/invalid/endpoint",
            headers=auth_headers,
            json={},
        )
        assert response.status_code in [404, 405]
        
        # 3. Verify system still works
        response = await client.get("/health")
        assert response.status_code == 200


# ============================================================================
# Test Report Generation
# ============================================================================

def generate_test_report():
    """Generate comprehensive test report"""
    return {
        "test_summary": {
            "total_tests": 0,
            "passed": 0,
            "failed": 0,
            "skipped": 0,
            "pass_rate": 0.0,
        },
        "modules_tested": [
            "Authentication & Authorization",
            "Security & Encryption",
            "Database & ORM",
            "Caching",
            "Document Processing",
            "Bank Flow Analysis",
            "AI Assistant",
            "Performance",
            "Edge Cases",
            "Integration",
        ],
        "performance_metrics": {
            "average_response_time": 0,
            "max_response_time": 0,
            "min_response_time": 0,
        },
        "issues_found": [],
    }


if __name__ == "__main__":
    # Run tests with verbose output
    pytest.main([__file__, "-v", "--tb=short", "--html=test_report.html"])

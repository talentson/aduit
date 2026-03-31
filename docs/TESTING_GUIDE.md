# 🔬 Audit System - Testing Guide

## Overview

This document provides comprehensive guidance on testing the Audit System, including test architecture, execution methods, reporting, and best practices.

## Table of Contents

1. [Test Architecture](#test-architecture)
2. [Test Categories](#test-categories)
3. [Running Tests](#running-tests)
4. [Test Reports](#test-reports)
5. [Writing Tests](#writing-tests)
6. [Continuous Integration](#continuous-integration)
7. [Troubleshooting](#troubleshooting)

## Test Architecture

### File Structure

```
tests/
├── __init__.py                          # Package initialization
├── conftest.py                          # Pytest fixtures and configuration
├── pytest.ini                           # Pytest configuration
├── test_comprehensive.py                # Comprehensive test suite (130+ tests)
├── test_phase1_optimizations.py         # Phase 1 optimization tests
├── test_api.py                          # API endpoint tests
├── test_auth.py                         # Authentication tests
├── test_database.py                     # Database tests
├── test_performance.py                  # Performance tests
├── test_security.py                     # Security tests
├── test_report_generator.py             # Report generator
├── run_comprehensive_tests.py           # Test runner script
├── integration/                         # Integration tests
│   ├── test_api_integration.py
│   └── test_service_integration.py
└── test_reports/                        # Generated reports
    ├── test_report_YYYYMMDD_HHMMSS.html
    ├── test_report_YYYYMMDD_HHMMSS.json
    └── test_report_YYYYMMDD_HHMMSS.md
```

### Test Fixtures

Key fixtures in `conftest.py`:

```python
@pytest.fixture
async def db_session() -> AsyncSession:
    """Async database session with in-memory SQLite"""

@pytest.fixture
async def client(app) -> AsyncClient:
    """Test HTTP client"""

@pytest.fixture
async def test_user(db_session) -> User:
    """Standard test user (Viewer role)"""

@pytest.fixture
async def admin_user(db_session) -> User:
    """Admin user (Admin role)"""

@pytest.fixture
async def auth_token(client, test_user) -> str:
    """JWT authentication token"""

@pytest.fixture
def auth_headers(auth_token) -> dict:
    """Authorization headers dict"""
```

## Test Categories

### 1. Authentication & Authorization (15 tests)

**Tests:**
- User registration
- User login (success/failure)
- JWT token generation/decoding
- Password hashing/verification
- Current user retrieval
- Role-based access control
- Permission checking

**Example:**
```python
@pytest.mark.asyncio
async def test_user_login_success(self, client: AsyncClient):
    response = await client.post(
        "/auth/login",
        data={"username": "testuser", "password": "testpassword123"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
```

### 2. Security & Encryption (12 tests)

**Tests:**
- AES-256-GCM encryption/decryption
- Fernet encryption/decryption
- RSA key generation and encryption
- Password hashing (bcrypt)
- Security token generation
- Special character handling

**Example:**
```python
def test_aes_encryption_decryption(self):
    manager = CryptoManager.generate_key()
    original = "Sensitive information"
    encrypted = manager.encrypt_aes(original)
    decrypted = manager.decrypt_aes(encrypted)
    assert decrypted == original
```

### 3. Database Operations (20 tests)

**Tests:**
- Create users, projects, records
- Query with filters
- Update records
- Delete records
- Relationship queries
- Transaction handling

**Example:**
```python
@pytest.mark.asyncio
async def test_create_user(self, db_session: AsyncSession):
    user = User(
        username="dbtest",
        email="dbtest@example.com",
        hashed_password=get_password_hash("password123"),
        role=UserRole.AUDITOR,
    )
    db_session.add(user)
    await db_session.commit()
    assert user.id is not None
```

### 4. Caching (10 tests)

**Tests:**
- Cache set/get operations
- Cache expiration
- Cache deletion
- Batch operations
- Cache decorators
- Cache statistics
- Concurrent cache operations

**Example:**
```python
@pytest.mark.asyncio
async def test_cache_set_get(self):
    await cache_manager.set("test_key", "test_value", ttl=60)
    value = await cache_manager.get("test_key")
    assert value == "test_value"
```

### 5. Document Processing (8 tests)

**Tests:**
- Document upload
- Document parsing
- Document analysis
- Batch document processing
- File type validation

### 6. Bank Flow Analysis (6 tests)

**Tests:**
- Bank flow data upload
- Flow analysis
- Anomaly detection
- Large dataset handling

### 7. AI Assistant (6 tests)

**Tests:**
- AI chat functionality
- AI suggestions
- Document summarization
- Error handling

### 8. Performance (8 tests)

**Tests:**
- Concurrent request handling (50 requests)
- Database query performance (100 records)
- Cache performance (100 operations)
- Encryption performance (100 operations)

**Example:**
```python
@pytest.mark.asyncio
async def test_concurrent_requests(self, client: AsyncClient):
    results = await asyncio.gather(
        *[client.get("/health") for _ in range(50)]
    )
    assert all(r.status_code == 200 for r in results)
```

### 9. Edge Cases (12 tests)

**Tests:**
- Empty database queries
- Invalid authentication tokens
- Nonexistent resources
- Invalid input data
- Large file uploads (10MB)
- Cache with None values
- Special characters
- Encryption with empty strings

### 10. Integration (6 tests)

**Tests:**
- Complete audit workflow
- Multi-user collaboration
- Error recovery scenarios

## Running Tests

### Quick Start

#### Windows
```batch
run_tests.bat
```

#### Linux/Mac
```bash
./run_tests.sh
```

#### Cross-platform (Python)
```bash
python run_tests.py
```

### Command Line Options

```bash
# Run all tests
python tests/run_comprehensive_tests.py

# Run quick test suite
python tests/run_comprehensive_tests.py --quick

# Run Phase 1 tests
python tests/run_comprehensive_tests.py --phase1

# Custom output directory
python tests/run_comprehensive_tests.py --output my_reports
```

### Using Pytest Directly

```bash
# Run all tests
pytest tests/

# Verbose output
pytest tests/ -v

# Specific test file
pytest tests/test_comprehensive.py

# Specific test class
pytest tests/test_comprehensive.py::TestAuthenticationModule

# Specific test
pytest tests/test_comprehensive.py::TestAuthenticationModule::test_user_login_success

# With markers
pytest tests/ -m auth
pytest tests/ -m security
pytest tests/ -m performance

# Coverage report
pytest tests/ --cov=app --cov-report=html

# Parallel execution
pytest tests/ -n auto
```

## Test Reports

### Report Formats

Three report formats are generated:

1. **HTML** - Beautiful, interactive report
2. **JSON** - Machine-readable data
3. **Markdown** - Human-readable summary

### Report Contents

- Overall test summary
- Module-by-module results
- Pass rates and progress indicators
- Issue tracking with severity levels
- Performance metrics
- Duration statistics

### Viewing Reports

```bash
# Windows
start test_reports\comprehensive_test_report_*.html

# macOS
open test_reports/comprehensive_test_report_*.html

# Linux
xdg-open test_reports/comprehensive_test_report_*.html
```

### Report Metrics

**Pass Rate Interpretation:**
- **90%+** 🎉 Excellent - All systems functioning perfectly
- **75-90%** ✅ Good - Stable with minor issues
- **50-75%** ⚠️ Warning - Review needed
- **<50%** ❌ Critical - Immediate attention required

**Performance Metrics:**
- Average response time
- Database query performance
- Cache hit rate
- Encryption/decryption speed

## Writing Tests

### Test Template

```python
"""
Module Description
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

class TestYourModule:
    """Test your module functionality"""

    @pytest.mark.asyncio
    async def test_your_function(self, client: AsyncClient, auth_headers: dict):
        """Test your function"""
        response = await client.get(
            "/api/endpoint",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        assert "expected_field" in data

    @pytest.mark.unit
    def test_unit_function(self):
        """Test unit function"""
        # Your unit test logic
        pass
```

### Best Practices

1. **Descriptive Test Names**
   ```python
   # Good
   async def test_user_login_with_valid_credentials(self):
   
   # Bad
   async def test_login(self):
   ```

2. **Arrange-Act-Assert Pattern**
   ```python
   async def test_create_project(self):
       # Arrange
       project_data = {"name": "Test", "target": "Target"}
       
       # Act
       response = await client.post("/api/projects", json=project_data)
       
       # Assert
       assert response.status_code == 200
       assert response.json()["name"] == "Test"
   ```

3. **Use Fixtures**
   ```python
   async def test_with_fixture(self, db_session: AsyncSession):
       user = await create_test_user(db_session)
       # Use user...
   ```

4. **Test Both Success and Failure**
   ```python
   async def test_login_success(self):
       # Test successful login
   
   async def test_login_failure_wrong_password(self):
       # Test failed login
   ```

5. **Add Appropriate Markers**
   ```python
   @pytest.mark.unit
   def test_unit_function(self):
       pass
   
   @pytest.mark.integration
   @pytest.mark.asyncio
   async def test_integration(self):
       pass
   
   @pytest.mark.performance
   @pytest.mark.slow
   async def test_performance(self):
       pass
   ```

6. **Keep Tests Independent**
   ```python
   # Each test should work in isolation
   async def test_1(self):
       # Don't depend on test_2
   
   async def test_2(self):
       # Don't depend on test_1
   ```

7. **Mock External Dependencies**
   ```python
   from unittest.mock import patch, AsyncMock
   
   @patch('app.services.llm_service.OpenAIService')
   async def test_with_mock(self, mock_openai):
       mock_openai.return_value = AsyncMock()
       # Test without calling real OpenAI
   ```

8. **Clean Up Resources**
   ```python
   @pytest.fixture
   async def temp_file():
       path = Path("temp.txt")
       path.write_text("test")
       yield path
       path.unlink()  # Cleanup
   ```

## Continuous Integration

### GitHub Actions Example

```yaml
name: Tests

on:
  push:
    branches: [main, develop]
  pull_request:
    branches: [main, develop]

jobs:
  test:
    runs-on: ubuntu-latest
    
    strategy:
      matrix:
        python-version: ['3.11', '3.12']
    
    steps:
    - uses: actions/checkout@v3
    
    - name: Set up Python ${{ matrix.python-version }}
      uses: actions/setup-python@v4
      with:
        python-version: ${{ matrix.python-version }}
    
    - name: Cache pip dependencies
      uses: actions/cache@v3
      with:
        path: ~/.cache/pip
        key: ${{ runner.os }}-pip-${{ hashFiles('**/requirements.txt') }}
        restore-keys: |
          ${{ runner.os }}-pip-
    
    - name: Install dependencies
      run: |
        python -m pip install --upgrade pip
        pip install -r requirements.txt
        pip install pytest pytest-asyncio pytest-html pytest-json-report pytest-cov
    
    - name: Run tests
      run: |
        python tests/run_comprehensive_tests.py
    
    - name: Upload coverage to Codecov
      uses: codecov/codecov-action@v3
      with:
        files: ./coverage.xml
        flags: unittests
        name: codecov-umbrella
    
    - name: Upload test reports
      uses: actions/upload-artifact@v3
      if: always()
      with:
        name: test-reports-py${{ matrix.python-version }}
        path: test_reports/
        retention-days: 30
    
    - name: Upload test results
      uses: EnricoMi/publish-unit-test-result-action@v2
      if: always()
      with:
        files: test_reports/*.json
```

### GitLab CI Example

```yaml
test:
  image: python:3.12
  
  before_script:
    - pip install -r requirements.txt
    - pip install pytest pytest-asyncio pytest-html pytest-json-report pytest-cov
  
  script:
    - python tests/run_comprehensive_tests.py
  
  artifacts:
    when: always
    paths:
      - test_reports/
    reports:
      junit: test_reports/*.xml
```

## Troubleshooting

### Common Issues

#### 1. Import Errors

**Problem:** `ModuleNotFoundError: No module named 'app'`

**Solution:**
```bash
export PYTHONPATH="${PYTHONPATH}:$(pwd)"
# Or add to conftest.py:
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
```

#### 2. Database Connection Errors

**Problem:** `sqlalchemy.exc.DBAPIError`

**Solution:**
```bash
# Use in-memory database for testing
export DATABASE_URL="sqlite+aiosqlite:///:memory:"

# Or update conftest.py
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
```

#### 3. Async Tests Hanging

**Problem:** Tests timeout or hang indefinitely

**Solution:**
```bash
# Increase timeout
pytest tests/ --asyncio-timeout=60

# Or add to pytest.ini
asyncio_mode = auto
asyncio_timeout = 60
```

#### 4. Port Already in Use

**Problem:** `OSError: [Errno 48] Address already in use`

**Solution:**
```bash
# Find and kill process
lsof -ti:8000 | xargs kill -9  # Linux/Mac
netstat -ano | findstr :8000  # Windows

# Or use different port in test fixtures
```

#### 5. Module Import Issues

**Problem:** Tests fail to import project modules

**Solution:**
```bash
# Install in development mode
pip install -e .

# Or add __init__.py to all package directories
```

### Debug Tips

1. **Enable verbose output**
   ```bash
   pytest tests/ -vv --tb=long
   ```

2. **Run single test**
   ```bash
   pytest tests/test_comprehensive.py::TestAuthenticationModule::test_user_login_success -v
   ```

3. **Stop at first failure**
   ```bash
   pytest tests/ -x
   ```

4. **Show local variables**
   ```bash
   pytest tests/ --showlocals
   ```

5. **Use debugger**
   ```python
   import pytest
   def test_something():
       pytest.set_trace()
       # Your test code
   ```

## Test Coverage Goals

| Category | Target Coverage | Current |
|----------|-----------------|---------|
| Overall | >85% | ~85% |
| Authentication | >90% | ~90% |
| Security | >95% | ~95% |
| Database | >85% | ~85% |
| Cache | >90% | ~90% |
| API | >80% | ~75% |

## Additional Resources

- [Pytest Documentation](https://docs.pytest.org/)
- [FastAPI Testing Guide](https://fastapi.tiangolo.com/tutorial/testing/)
- [SQLAlchemy Async Guide](https://docs.sqlalchemy.org/en/14/orm/extensions/asyncio.html)
- [AsyncIO Documentation](https://docs.python.org/3/library/asyncio.html)

## Support

For issues or questions:
1. Check existing tests for examples
2. Review this guide
3. Check pytest documentation
4. Open an issue with details

---

**Document Version:** 1.0.0  
**Last Updated:** 2026-03-09  
**Maintained By:** Audit System Team

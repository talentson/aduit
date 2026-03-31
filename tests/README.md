# Audit System Test Suite

Comprehensive test suite for the Audit System, covering all core functionality modules, business logic, user interactions, and edge cases.

## 📋 Table of Contents

- [Overview](#overview)
- [Test Structure](#test-structure)
- [Running Tests](#running-tests)
- [Test Coverage](#test-coverage)
- [Test Reports](#test-reports)
- [Continuous Integration](#continuous-integration)

## 🔍 Overview

The test suite provides comprehensive coverage of the Audit System functionality, including:

- **Authentication & Authorization** - User management, JWT tokens, RBAC
- **Security & Encryption** - AES, Fernet, RSA, password hashing
- **Database Operations** - CRUD, queries, relationships, async operations
- **Caching** - Set/get/delete, batch operations, decorators
- **Document Processing** - Upload, parsing, analysis
- **Bank Flow Analysis** - Data upload, analysis, anomaly detection
- **AI Assistant** - Chat, suggestions, summarization
- **Performance** - Concurrent requests, benchmarks
- **Edge Cases** - Error handling, boundary conditions
- **Integration** - Complete workflows, multi-user scenarios

## 📁 Test Structure

```
tests/
├── __init__.py
├── conftest.py                    # Pytest fixtures and configuration
├── pytest.ini                     # Pytest configuration
├── test_comprehensive.py          # Comprehensive test suite
├── test_phase1_optimizations.py    # Phase 1 optimization tests
├── test_api.py                    # API endpoint tests
├── test_auth.py                   # Authentication tests
├── test_database.py               # Database tests
├── test_performance.py            # Performance tests
├── test_security.py               # Security tests
├── test_report_generator.py       # Test report generator
├── run_comprehensive_tests.py     # Test runner script
├── integration/                   # Integration tests
│   ├── test_api_integration.py
│   └── test_service_integration.py
└── test_reports/                 # Generated reports
    ├── test_report_YYYYMMDD_HHMMSS.html
    ├── test_report_YYYYMMDD_HHMMSS.json
    └── test_report_YYYYMMDD_HHMMSS.md
```

## 🚀 Running Tests

### Prerequisites

```bash
# Install test dependencies
pip install pytest pytest-asyncio pytest-html pytest-json-report httpx aiosqlite

# Optional: Install coverage tools
pip install pytest-cov
```

### Quick Start

```bash
# Run all comprehensive tests
python tests/run_comprehensive_tests.py

# Run quick test suite (subset of tests)
python tests/run_comprehensive_tests.py --quick

# Run Phase 1 optimization tests only
python tests/run_comprehensive_tests.py --phase1

# Run with custom output directory
python tests/run_comprehensive_tests.py --output my_reports
```

### Using Pytest Directly

```bash
# Run all tests
pytest tests/

# Run with verbose output
pytest tests/ -v

# Run specific test file
pytest tests/test_comprehensive.py

# Run specific test class
pytest tests/test_comprehensive.py::TestAuthenticationModule

# Run specific test
pytest tests/test_comprehensive.py::TestAuthenticationModule::test_user_login_success

# Run tests with specific marker
pytest tests/ -m auth

# Run tests and generate coverage report
pytest tests/ --cov=app --cov-report=html

# Run tests in parallel (requires pytest-xdist)
pytest tests/ -n auto
```

### Running Individual Test Modules

```bash
# Authentication tests
pytest tests/test_comprehensive.py::TestAuthenticationModule -v

# Security tests
pytest tests/test_comprehensive.py::TestEncryptionModule -v

# Database tests
pytest tests/test_comprehensive.py::TestDatabaseOperations -v

# Cache tests
pytest tests/test_comprehensive.py::TestCachingModule -v

# Performance tests
pytest tests/test_comprehensive.py::TestPerformance -v
```

## 📊 Test Coverage

### Module Breakdown

| Module | Test Count | Coverage |
|--------|-----------|----------|
| Authentication & Authorization | 15 | 90%+ |
| Authorization | 8 | 85%+ |
| Encryption & Security | 12 | 95%+ |
| Security Audit | 6 | 90%+ |
| Database Operations | 20 | 85%+ |
| Async Repository | 12 | 80%+ |
| Caching | 10 | 90%+ |
| Document Processing | 8 | 75%+ |
| Bank Flow Analysis | 6 | 70%+ |
| AI Assistant | 6 | 60%+ |
| Performance | 8 | 100%+ |
| Edge Cases | 12 | 90%+ |
| Integration | 6 | 70%+ |
| **Total** | **~130** | **85%+** |

### Coverage by Type

- **Unit Tests**: ~80 tests
- **Integration Tests**: ~30 tests
- **Performance Tests**: ~20 tests
- **Edge Case Tests**: ~12 tests

## 📈 Test Reports

The test suite automatically generates detailed reports in three formats:

### HTML Report

Beautiful, interactive HTML report with:
- Overall test summary
- Module-by-module results
- Progress bars and visual indicators
- Issue tracking
- Performance metrics

**Location**: `test_reports/comprehensive_test_report_YYYYMMDD_HHMMSS.html`

### JSON Report

Machine-readable JSON report with:
- Structured test results
- Detailed error information
- Performance metrics
- Issue metadata

**Location**: `test_reports/comprehensive_test_report_YYYYMMDD_HHMMSS.json`

### Markdown Report

Human-readable markdown report with:
- ASCII-based tables
- Detailed descriptions
- Issue summaries
- Coverage statistics

**Location**: `test_reports/comprehensive_test_report_YYYYMMDD_HHMMSS.md`

### Viewing Reports

```bash
# Open HTML report in browser
# Windows
start test_reports/comprehensive_test_report_*.html

# macOS
open test_reports/comprehensive_test_report_*.html

# Linux
xdg-open test_reports/comprehensive_test_report_*.html
```

## 🏷️ Test Markers

Tests are categorized using pytest markers:

```bash
# Run only unit tests
pytest tests/ -m unit

# Run only integration tests
pytest tests/ -m integration

# Run only performance tests
pytest tests/ -m performance

# Run only security tests
pytest tests/ -m security

# Run excluding slow tests
pytest tests/ -m "not slow"

# Run authentication tests
pytest tests/ -m auth

# Run database tests
pytest tests/ -m db

# Run cache tests
pytest tests/ -m cache
```

## 🎯 Test Fixtures

Key fixtures available in `conftest.py`:

- `db_session` - Async database session
- `client` - Test HTTP client
- `test_user` - Test user fixture
- `admin_user` - Admin user fixture
- `auth_token` - Authentication token
- `auth_headers` - Authorization headers
- `sample_document` - Sample document data
- `sample_audit_data` - Sample audit data

## 📝 Writing New Tests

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

    @pytest.mark.asyncio
    async def test_edge_case(self, db_session: AsyncSession):
        """Test edge case"""
        # Your test logic
        pass

    @pytest.mark.unit
    def test_unit_function(self):
        """Test unit function"""
        # Your unit test logic
        pass
```

### Best Practices

1. **Use descriptive test names** - `test_user_login_with_valid_credentials`
2. **Arrange-Act-Assert pattern** - Clear separation of setup, execution, and verification
3. **Use fixtures** - Reuse common setup code
4. **Test both success and failure cases**
5. **Add appropriate markers** - `@pytest.mark.unit`, `@pytest.mark.integration`, etc.
6. **Keep tests independent** - Each test should be able to run in isolation
7. **Mock external dependencies** - Use `unittest.mock` for external services
8. **Clean up resources** - Use fixtures with proper cleanup

## 🔧 Continuous Integration

### GitHub Actions Example

```yaml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    
    steps:
    - uses: actions/checkout@v2
    
    - name: Set up Python
      uses: actions/setup-python@v2
      with:
        python-version: '3.12'
    
    - name: Install dependencies
      run: |
        pip install -r requirements.txt
        pip install pytest pytest-asyncio pytest-html pytest-json-report
    
    - name: Run tests
      run: |
        python tests/run_comprehensive_tests.py
    
    - name: Upload reports
      uses: actions/upload-artifact@v2
      with:
        name: test-reports
        path: test_reports/
```

## 🐛 Troubleshooting

### Common Issues

1. **Import errors**
   ```bash
   # Ensure you're in the project root
   cd /path/to/audit_system
   export PYTHONPATH="${PYTHONPATH}:$(pwd)"
   ```

2. **Database connection errors**
   ```bash
   # Check DATABASE_URL in .env
   # Use in-memory database for testing
   export DATABASE_URL="sqlite+aiosqlite:///:memory:"
   ```

3. **Async tests hanging**
   ```bash
   # Increase timeout
   pytest tests/ --asyncio-timeout=60
   ```

4. **Port already in use**
   ```bash
   # Use different port or stop conflicting services
   pytest tests/ --port=8001
   ```

## 📚 Additional Resources

- [Pytest Documentation](https://docs.pytest.org/)
- [FastAPI Testing Guide](https://fastapi.tiangolo.com/tutorial/testing/)
- [SQLAlchemy Async Guide](https://docs.sqlalchemy.org/en/14/orm/extensions/asyncio.html)

## 🤝 Contributing

When adding new features, please:

1. Write comprehensive tests
2. Maintain >85% code coverage
3. Update this README if needed
4. Run the full test suite before submitting

## 📞 Support

For issues or questions:
1. Check existing tests for examples
2. Review the pytest documentation
3. Check the troubleshooting section
4. Open an issue with details

---

**Test Suite Version**: 1.0.0  
**Last Updated**: 2026-03-09  
**Maintained By**: Audit System Team

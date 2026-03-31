# 🚀 Audit System - Quick Test Guide

## Quick Start

```bash
# 1. Run all comprehensive tests
python tests/run_comprehensive_tests.py

# 2. Run quick tests only
python tests/run_comprehensive_tests.py --quick

# 3. Run Phase 1 optimization tests
python tests/run_comprehensive_tests.py --phase1

# 4. Run with pytest directly
pytest tests/test_comprehensive.py -v

# 5. Run specific module tests
pytest tests/test_comprehensive.py::TestAuthenticationModule -v
```

## Test Reports

After running tests, reports will be generated in `test_reports/` directory:

- **HTML Report**: Beautiful interactive report
- **JSON Report**: Machine-readable data
- **Markdown Report**: Human-readable summary

## Understanding Test Results

### Pass Rate Interpretation

- **90%+** 🎉 Excellent - All systems functioning perfectly
- **75-90%** ✅ Good - Stable with minor issues
- **50-75%** ⚠️ Warning - Review needed
- **<50%** ❌ Critical - Immediate attention required

### Test Categories

1. **Authentication & Authorization** - User management, JWT, RBAC
2. **Security & Encryption** - AES, Fernet, RSA, password hashing
3. **Database Operations** - CRUD, queries, async operations
4. **Caching** - Set/get/delete, batch operations
5. **Document Processing** - Upload, parsing, analysis
6. **Bank Flow Analysis** - Data upload, analysis, anomalies
7. **AI Assistant** - Chat, suggestions, summarization
8. **Performance** - Concurrent requests, benchmarks
9. **Edge Cases** - Error handling, boundary conditions
10. **Integration** - Complete workflows, multi-user scenarios

## Common Commands

```bash
# Run with coverage
pytest tests/ --cov=app --cov-report=html

# Run in parallel
pytest tests/ -n auto

# Run only failed tests
pytest tests/ --lf

# Run until first failure
pytest tests/ -x

# Run with verbose output
pytest tests/ -vv

# Run specific markers
pytest tests/ -m auth
pytest tests/ -m security
pytest tests/ -m performance
```

## Troubleshooting

### Import Errors
```bash
export PYTHONPATH="${PYTHONPATH}:$(pwd)"
```

### Database Errors
```bash
export DATABASE_URL="sqlite+aiosqlite:///:memory:"
```

### Timeout Issues
```bash
pytest tests/ --asyncio-timeout=60
```

## Test Coverage Goals

- **Overall Coverage**: >85%
- **Critical Modules**: >90%
- **Security Tests**: 100%
- **Performance Tests**: 100%

## Support

For detailed information, see `tests/README.md`

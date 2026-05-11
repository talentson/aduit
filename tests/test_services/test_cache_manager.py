"""Tests for cache manager shim and CacheManager."""
import pytest
from unittest.mock import patch


@pytest.mark.unit
class TestCacheManagerImport:
    """Test cache_manager module imports work correctly."""

    def test_import_cache_manager(self):
        """Import CacheManager from cache_manager shim."""
        from app.services.cache_manager import CacheManager
        assert CacheManager is not None

    def test_import_get_cache(self):
        """Import get_cache from cache_manager shim."""
        from app.services.cache_manager import get_cache
        assert callable(get_cache)

    def test_import_get_cache_manager(self):
        """Import get_cache_manager from cache_manager shim."""
        from app.services.cache_manager import get_cache_manager
        assert callable(get_cache_manager)


@pytest.mark.unit
class TestCacheManagerInstance:
    """Test CacheManager instance creation."""

    def test_create_cache_manager(self):
        """Create a CacheManager instance."""
        from app.services.cache_manager import CacheManager
        cm = CacheManager()
        assert cm is not None

    def test_cache_manager_has_cache_property(self):
        """CacheManager instance has expected attributes."""
        from app.services.cache_manager import CacheManager
        cm = CacheManager()
        assert hasattr(cm, "get")
        assert hasattr(cm, "set")

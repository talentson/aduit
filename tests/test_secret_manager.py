import pytest
import asyncio
from unittest.mock import patch, MagicMock

from app.core.secret_manager import SecretManager, get_secret_manager


class TestSecretManager:
    @pytest.fixture
    def sm(self):
        return SecretManager()

    def test_init(self, sm):
        assert sm._cache == {}
        assert sm._encrypted_keys == {}

    def test_encrypt_decrypt(self, sm):
        plaintext = "my-secret-api-key-123"
        encrypted = sm.encrypt_value(plaintext)
        assert encrypted != plaintext
        assert encrypted.startswith("enc:")
        decrypted = sm.decrypt_value(encrypted)
        assert decrypted == plaintext

    def test_set_and_get_api_key(self, sm):
        sm.set_encrypted_api_key("openai", "sk-test123")
        result = sm.get_api_key("openai")
        assert result == "sk-test123"

    def test_get_nonexistent_key(self, sm):
        result = sm.get_api_key("nonexistent")
        assert result is None

    @pytest.mark.asyncio
    async def test_load_from_env(self):
        with patch.dict("os.environ", {"OPENAI_API_KEY": "sk-env-test"}):
            sm = SecretManager()
            result = sm.get_api_key("openai")
            assert result == "sk-env-test"

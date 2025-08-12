"""Tests for authentication and authorization."""

import os
import pytest
from unittest.mock import Mock, patch
from fastapi import HTTPException, Request

from app.auth import APIKeyAuth, WebhookAuth


class TestAPIKeyAuth:
    """Test API key authentication."""
    
    @pytest.fixture
    def api_key_auth(self):
        """Create APIKeyAuth instance with test key."""
        with patch.dict(os.environ, {"API_KEY": "test-api-key"}):
            return APIKeyAuth()
    
    def test_validate_api_key_bearer_token_valid(self, api_key_auth):
        """Test valid Bearer token authentication."""
        mock_request = Mock(spec=Request)
        mock_request.headers = {"Authorization": "Bearer test-api-key"}
        
        # Should not raise exception
        result = api_key_auth.validate_api_key(mock_request)
        assert result is True
    
    def test_validate_api_key_x_api_key_valid(self, api_key_auth):
        """Test valid X-API-Key header authentication."""
        mock_request = Mock(spec=Request)
        mock_request.headers = {"X-API-Key": "test-api-key"}
        
        # Should not raise exception
        result = api_key_auth.validate_api_key(mock_request)
        assert result is True
    
    def test_validate_api_key_bearer_token_invalid(self, api_key_auth):
        """Test invalid Bearer token authentication."""
        mock_request = Mock(spec=Request)
        mock_request.headers = {"Authorization": "Bearer wrong-key"}
        
        with pytest.raises(HTTPException) as exc_info:
            api_key_auth.validate_api_key(mock_request)
        
        assert exc_info.value.status_code == 401
        assert "Invalid or missing API key" in exc_info.value.detail
    
    def test_validate_api_key_x_api_key_invalid(self, api_key_auth):
        """Test invalid X-API-Key header authentication."""
        mock_request = Mock(spec=Request)
        mock_request.headers = {"X-API-Key": "wrong-key"}
        
        with pytest.raises(HTTPException) as exc_info:
            api_key_auth.validate_api_key(mock_request)
        
        assert exc_info.value.status_code == 401
    
    def test_validate_api_key_missing_headers(self, api_key_auth):
        """Test authentication with missing headers."""
        mock_request = Mock(spec=Request)
        mock_request.headers = {}
        
        with pytest.raises(HTTPException) as exc_info:
            api_key_auth.validate_api_key(mock_request)
        
        assert exc_info.value.status_code == 401
    
    def test_validate_api_key_malformed_bearer(self, api_key_auth):
        """Test authentication with malformed Bearer token."""
        mock_request = Mock(spec=Request)
        mock_request.headers = {"Authorization": "InvalidFormat"}
        
        with pytest.raises(HTTPException) as exc_info:
            api_key_auth.validate_api_key(mock_request)
        
        assert exc_info.value.status_code == 401
    
    def test_api_key_not_configured(self):
        """Test behavior when API key is not configured."""
        with patch.dict(os.environ, {}, clear=True):
            auth = APIKeyAuth()
            mock_request = Mock(spec=Request)
            mock_request.headers = {"Authorization": "Bearer test-key"}
            
            with pytest.raises(HTTPException) as exc_info:
                auth.validate_api_key(mock_request)
            
            assert exc_info.value.status_code == 500
            assert "API key not configured" in exc_info.value.detail


class TestWebhookAuth:
    """Test webhook authentication."""
    
    @pytest.fixture
    def webhook_auth_no_secret(self):
        """Create WebhookAuth without webhook secret."""
        with patch.dict(os.environ, {"API_KEY": "test-api-key"}, clear=True):
            return WebhookAuth()
    
    @pytest.fixture
    def webhook_auth_with_secret(self):
        """Create WebhookAuth with webhook secret."""
        with patch.dict(os.environ, {
            "API_KEY": "test-api-key",
            "WEBHOOK_SECRET": "test-secret"
        }, clear=True):
            return WebhookAuth()
    
    @pytest.mark.asyncio
    async def test_validate_webhook_no_secret(self, webhook_auth_no_secret):
        """Test webhook validation without secret (only API key check)."""
        mock_request = Mock(spec=Request)
        mock_request.headers = {"Authorization": "Bearer test-api-key"}
        
        # Should not raise exception
        result = await webhook_auth_no_secret.validate_webhook(mock_request)
        assert result is True
    
    @pytest.mark.asyncio
    async def test_validate_webhook_with_secret_valid(self, webhook_auth_with_secret):
        """Test webhook validation with valid signature."""
        mock_request = Mock(spec=Request)
        mock_request.headers = {
            "Authorization": "Bearer test-api-key",
            "X-Signature": "sha256=validhash"
        }
        
        # Mock the body and HMAC verification
        mock_request.body.return_value = b'{"test": "data"}'
        
        with patch('app.auth.verify_hmac_signature', return_value=True):
            result = await webhook_auth_with_secret.validate_webhook(mock_request)
            assert result is True
    
    @pytest.mark.asyncio
    async def test_validate_webhook_with_secret_invalid(self, webhook_auth_with_secret):
        """Test webhook validation with invalid signature."""
        mock_request = Mock(spec=Request)
        mock_request.headers = {
            "Authorization": "Bearer test-api-key",
            "X-Signature": "sha256=invalidhash"
        }
        
        # Mock the body and HMAC verification
        mock_request.body.return_value = b'{"test": "data"}'
        
        with patch('app.auth.verify_hmac_signature', return_value=False):
            with pytest.raises(HTTPException) as exc_info:
                await webhook_auth_with_secret.validate_webhook(mock_request)
            
            assert exc_info.value.status_code == 401
            assert "Invalid webhook signature" in exc_info.value.detail
    
    @pytest.mark.asyncio
    async def test_validate_webhook_missing_signature(self, webhook_auth_with_secret):
        """Test webhook validation with missing signature when secret is configured."""
        mock_request = Mock(spec=Request)
        mock_request.headers = {"Authorization": "Bearer test-api-key"}
        
        with pytest.raises(HTTPException) as exc_info:
            await webhook_auth_with_secret.validate_webhook(mock_request)
        
        assert exc_info.value.status_code == 401
        assert "Missing webhook signature" in exc_info.value.detail
    
    @pytest.mark.asyncio
    async def test_validate_webhook_invalid_api_key(self, webhook_auth_no_secret):
        """Test webhook validation with invalid API key."""
        mock_request = Mock(spec=Request)
        mock_request.headers = {"Authorization": "Bearer wrong-key"}
        
        with pytest.raises(HTTPException) as exc_info:
            await webhook_auth_no_secret.validate_webhook(mock_request)
        
        assert exc_info.value.status_code == 401
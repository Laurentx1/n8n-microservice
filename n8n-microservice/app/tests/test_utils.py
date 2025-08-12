"""Tests for utility functions."""

import pytest
import uuid
from datetime import datetime

from app.utils import (
    generate_job_id,
    generate_correlation_id,
    get_current_timestamp,
    verify_hmac_signature,
    create_hmac_signature,
    sanitize_for_logging,
    extract_correlation_id
)


class TestGenerators:
    """Test ID and timestamp generators."""
    
    def test_generate_job_id(self):
        """Test job ID generation."""
        job_id = generate_job_id()
        assert isinstance(job_id, str)
        assert len(job_id) == 36  # UUID4 length
        # Verify it's a valid UUID
        uuid.UUID(job_id)
    
    def test_generate_correlation_id(self):
        """Test correlation ID generation."""
        correlation_id = generate_correlation_id()
        assert isinstance(correlation_id, str)
        assert len(correlation_id) == 36  # UUID4 length
        # Verify it's a valid UUID
        uuid.UUID(correlation_id)
    
    def test_get_current_timestamp(self):
        """Test timestamp generation."""
        timestamp = get_current_timestamp()
        assert isinstance(timestamp, str)
        # Verify it's a valid ISO timestamp
        datetime.fromisoformat(timestamp.replace('Z', '+00:00'))


class TestHMACSignature:
    """Test HMAC signature functions."""
    
    def test_create_hmac_signature(self):
        """Test HMAC signature creation."""
        payload = b'{"test": "data"}'
        secret = "test-secret"
        
        signature = create_hmac_signature(payload, secret)
        
        assert signature.startswith("sha256=")
        assert len(signature) == 71  # "sha256=" (7) + SHA256 hex (64)
    
    def test_verify_hmac_signature_valid(self):
        """Test HMAC signature verification with valid signature."""
        payload = b'{"test": "data"}'
        secret = "test-secret"
        
        signature = create_hmac_signature(payload, secret)
        
        assert verify_hmac_signature(payload, signature, secret) is True
    
    def test_verify_hmac_signature_invalid(self):
        """Test HMAC signature verification with invalid signature."""
        payload = b'{"test": "data"}'
        secret = "test-secret"
        invalid_signature = "sha256=invalidhex"
        
        assert verify_hmac_signature(payload, invalid_signature, secret) is False
    
    def test_verify_hmac_signature_wrong_format(self):
        """Test HMAC signature verification with wrong format."""
        payload = b'{"test": "data"}'
        secret = "test-secret"
        wrong_format = "md5=somehash"
        
        assert verify_hmac_signature(payload, wrong_format, secret) is False
    
    def test_verify_hmac_signature_different_secret(self):
        """Test HMAC signature verification with different secret."""
        payload = b'{"test": "data"}'
        secret1 = "test-secret-1"
        secret2 = "test-secret-2"
        
        signature = create_hmac_signature(payload, secret1)
        
        assert verify_hmac_signature(payload, signature, secret2) is False


class TestSanitization:
    """Test data sanitization for logging."""
    
    def test_sanitize_for_logging_sensitive_keys(self):
        """Test sanitization of sensitive keys."""
        data = {
            "api_key": "secret123",
            "password": "mypassword",
            "token": "jwt-token",
            "safe_data": "visible",
            "Authorization": "Bearer token"
        }
        
        sanitized = sanitize_for_logging(data)
        
        assert sanitized["api_key"] == "***REDACTED***"
        assert sanitized["password"] == "***REDACTED***"
        assert sanitized["token"] == "***REDACTED***"
        assert sanitized["safe_data"] == "visible"
        assert sanitized["Authorization"] == "***REDACTED***"
    
    def test_sanitize_for_logging_nested_dict(self):
        """Test sanitization of nested dictionaries."""
        data = {
            "user": {
                "name": "John",
                "api_key": "secret123"
            },
            "config": {
                "timeout": 30,
                "credentials": {
                    "password": "secret"
                }
            }
        }
        
        sanitized = sanitize_for_logging(data)
        
        assert sanitized["user"]["name"] == "John"
        assert sanitized["user"]["api_key"] == "***REDACTED***"
        assert sanitized["config"]["timeout"] == 30
        assert sanitized["config"]["credentials"]["password"] == "***REDACTED***"
    
    def test_sanitize_for_logging_no_sensitive_data(self):
        """Test sanitization with no sensitive data."""
        data = {
            "name": "John",
            "age": 30,
            "city": "New York"
        }
        
        sanitized = sanitize_for_logging(data)
        
        assert sanitized == data


class TestCorrelationId:
    """Test correlation ID extraction."""
    
    def test_extract_correlation_id_standard(self):
        """Test extraction with standard header."""
        headers = {"x-correlation-id": "test-correlation-123"}
        
        correlation_id = extract_correlation_id(headers)
        
        assert correlation_id == "test-correlation-123"
    
    def test_extract_correlation_id_alternative_headers(self):
        """Test extraction with alternative headers."""
        test_cases = [
            {"x-request-id": "req-123"},
            {"correlation-id": "corr-123"},
            {"request-id": "id-123"},
            {"X-CORRELATION-ID": "UPPER-123"}
        ]
        
        for headers in test_cases:
            correlation_id = extract_correlation_id(headers)
            assert correlation_id is not None
            assert correlation_id in headers.values() or correlation_id in [v for v in headers.values()]
    
    def test_extract_correlation_id_not_found(self):
        """Test extraction when no correlation ID present."""
        headers = {"content-type": "application/json"}
        
        correlation_id = extract_correlation_id(headers)
        
        assert correlation_id is None
    
    def test_extract_correlation_id_empty_headers(self):
        """Test extraction with empty headers."""
        headers = {}
        
        correlation_id = extract_correlation_id(headers)
        
        assert correlation_id is None
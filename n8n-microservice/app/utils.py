"""Utility functions for the microservice."""

import hashlib
import hmac
import uuid
import structlog
from datetime import datetime, timezone
from typing import Optional


logger = structlog.get_logger()


def generate_job_id() -> str:
    """Generate a unique job ID."""
    return str(uuid.uuid4())


def generate_correlation_id() -> str:
    """Generate a unique correlation ID."""
    return str(uuid.uuid4())


def get_current_timestamp() -> str:
    """Get current ISO timestamp."""
    return datetime.now(timezone.utc).isoformat()


def verify_hmac_signature(
    payload: bytes, signature: str, secret: str
) -> bool:
    """
    Verify HMAC-SHA256 signature.
    
    Args:
        payload: Raw request body as bytes
        signature: Signature from X-Signature header (format: sha256=<hex>)
        secret: Secret key for HMAC verification
        
    Returns:
        bool: True if signature is valid, False otherwise
    """
    try:
        if not signature.startswith('sha256='):
            logger.warning("Invalid signature format", signature_format=signature[:10])
            return False
            
        expected_signature = signature[7:]  # Remove 'sha256=' prefix
        computed_signature = hmac.new(
            secret.encode('utf-8'),
            payload,
            hashlib.sha256
        ).hexdigest()
        
        is_valid = hmac.compare_digest(computed_signature, expected_signature)
        
        if not is_valid:
            logger.warning("HMAC signature verification failed")
            
        return is_valid
        
    except Exception as e:
        logger.error("Error verifying HMAC signature", error=str(e))
        return False


def create_hmac_signature(payload: bytes, secret: str) -> str:
    """
    Create HMAC-SHA256 signature for payload.
    
    Args:
        payload: Raw payload as bytes
        secret: Secret key for HMAC
        
    Returns:
        str: Signature in format 'sha256=<hex>'
    """
    signature = hmac.new(
        secret.encode('utf-8'),
        payload,
        hashlib.sha256
    ).hexdigest()
    return f"sha256={signature}"


def sanitize_for_logging(data: dict) -> dict:
    """
    Remove sensitive information from data before logging.
    
    Args:
        data: Dictionary that may contain sensitive data
        
    Returns:
        dict: Sanitized dictionary safe for logging
    """
    sensitive_keys = {
        'api_key', 'token', 'password', 'secret', 'authorization',
        'x-api-key', 'bearer', 'credential', 'private_key'
    }
    
    sanitized = {}
    for key, value in data.items():
        if isinstance(key, str) and key.lower() in sensitive_keys:
            sanitized[key] = "***REDACTED***"
        elif isinstance(value, dict):
            sanitized[key] = sanitize_for_logging(value)
        else:
            sanitized[key] = value
    
    return sanitized


def extract_correlation_id(headers: dict) -> Optional[str]:
    """
    Extract correlation ID from request headers.
    
    Args:
        headers: Request headers dictionary
        
    Returns:
        str: Correlation ID if found, None otherwise
    """
    # Try different header variations
    correlation_headers = [
        'x-correlation-id',
        'x-request-id', 
        'correlation-id',
        'request-id'
    ]
    
    for header in correlation_headers:
        value = headers.get(header) or headers.get(header.upper())
        if value:
            return value
    
    return None


def setup_logging(correlation_id: Optional[str] = None, job_id: Optional[str] = None):
    """
    Setup structured logging context.
    
    Args:
        correlation_id: Optional correlation ID for request tracing
        job_id: Optional job ID for background task tracing
        
    Returns:
        Configured logger with context
    """
    context = {}
    if correlation_id:
        context['correlation_id'] = correlation_id
    if job_id:
        context['job_id'] = job_id
    
    return structlog.get_logger().bind(**context)
"""Authentication and authorization utilities."""

import os
import structlog
from typing import Optional
from fastapi import HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from .utils import verify_hmac_signature


logger = structlog.get_logger()
security = HTTPBearer()


class APIKeyAuth:
    """API Key authentication handler."""
    
    def __init__(self):
        self.api_key = os.getenv('API_KEY')
        if not self.api_key:
            logger.warning("API_KEY environment variable not set")
    
    def validate_api_key(self, request: Request) -> bool:
        """
        Validate API key from Authorization header or X-API-Key header.
        
        Args:
            request: FastAPI request object
            
        Returns:
            bool: True if API key is valid, False otherwise
            
        Raises:
            HTTPException: If authentication fails
        """
        if not self.api_key:
            logger.error("API_KEY not configured")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="API key not configured"
            )
        
        # Check Authorization header (Bearer token)
        auth_header = request.headers.get('Authorization')
        if auth_header and auth_header.startswith('Bearer '):
            provided_key = auth_header[7:]  # Remove 'Bearer ' prefix
            if provided_key == self.api_key:
                return True
        
        # Check X-API-Key header
        api_key_header = request.headers.get('X-API-Key')
        if api_key_header == self.api_key:
            return True
        
        logger.warning(
            "Invalid API key provided",
            has_auth_header=bool(auth_header),
            has_api_key_header=bool(api_key_header)
        )
        
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key"
        )


class WebhookAuth:
    """Webhook signature authentication handler."""
    
    def __init__(self):
        self.webhook_secret = os.getenv('WEBHOOK_SECRET')
        self.api_key_auth = APIKeyAuth()
    
    async def validate_webhook(self, request: Request) -> bool:
        """
        Validate webhook request with API key and optional signature.
        
        Args:
            request: FastAPI request object
            
        Returns:
            bool: True if webhook is valid, False otherwise
            
        Raises:
            HTTPException: If authentication fails
        """
        # First validate API key
        self.api_key_auth.validate_api_key(request)
        
        # If webhook secret is configured, verify signature
        if self.webhook_secret:
            signature = request.headers.get('X-Signature')
            if not signature:
                logger.warning("Webhook secret configured but no signature provided")
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Missing webhook signature"
                )
            
            # Get raw body for signature verification
            body = await request.body()
            if not verify_hmac_signature(body, signature, self.webhook_secret):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid webhook signature"
                )
            
            logger.debug("Webhook signature verified successfully")
        
        return True


# Global instances
api_key_auth = APIKeyAuth()
webhook_auth = WebhookAuth()


def get_api_key_dependency():
    """Dependency for API key authentication."""
    def validate(request: Request):
        api_key_auth.validate_api_key(request)
        return True
    return validate


def get_webhook_auth_dependency():
    """Dependency for webhook authentication."""
    async def validate(request: Request):
        await webhook_auth.validate_webhook(request)
        return True
    return validate
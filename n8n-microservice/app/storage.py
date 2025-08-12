"""Storage utilities for Redis and in-memory fallback."""

import json
import os
import structlog
from typing import Any, Dict, Optional
from datetime import datetime, timedelta

from .models import IdempotencyResult, ProcessingResult


logger = structlog.get_logger()


class MemoryStorage:
    """In-memory storage fallback when Redis is not available."""
    
    def __init__(self):
        self._data: Dict[str, Any] = {}
        self._expiry: Dict[str, datetime] = {}
    
    def _cleanup_expired(self):
        """Remove expired keys."""
        now = datetime.utcnow()
        expired_keys = [
            key for key, expiry in self._expiry.items()
            if expiry <= now
        ]
        for key in expired_keys:
            self._data.pop(key, None)
            self._expiry.pop(key, None)
    
    def set(self, key: str, value: str, expire_seconds: int = 3600) -> bool:
        """Set a key-value pair with expiration."""
        self._cleanup_expired()
        self._data[key] = value
        self._expiry[key] = datetime.utcnow() + timedelta(seconds=expire_seconds)
        return True
    
    def get(self, key: str) -> Optional[str]:
        """Get value by key."""
        self._cleanup_expired()
        return self._data.get(key)
    
    def exists(self, key: str) -> bool:
        """Check if key exists."""
        self._cleanup_expired()
        return key in self._data
    
    def delete(self, key: str) -> bool:
        """Delete a key."""
        self._data.pop(key, None)
        self._expiry.pop(key, None)
        return True


class RedisStorage:
    """Redis storage implementation."""
    
    def __init__(self, redis_client):
        self.client = redis_client
    
    def set(self, key: str, value: str, expire_seconds: int = 3600) -> bool:
        """Set a key-value pair with expiration."""
        try:
            result = self.client.setex(key, expire_seconds, value)
            return bool(result)
        except Exception as e:
            logger.error("Redis set operation failed", error=str(e), key=key)
            return False
    
    def get(self, key: str) -> Optional[str]:
        """Get value by key."""
        try:
            value = self.client.get(key)
            return value.decode('utf-8') if value else None
        except Exception as e:
            logger.error("Redis get operation failed", error=str(e), key=key)
            return None
    
    def exists(self, key: str) -> bool:
        """Check if key exists."""
        try:
            return bool(self.client.exists(key))
        except Exception as e:
            logger.error("Redis exists operation failed", error=str(e), key=key)
            return False
    
    def delete(self, key: str) -> bool:
        """Delete a key."""
        try:
            result = self.client.delete(key)
            return bool(result)
        except Exception as e:
            logger.error("Redis delete operation failed", error=str(e), key=key)
            return False


class StorageManager:
    """Main storage manager with Redis and in-memory fallback."""
    
    def __init__(self):
        self._storage = None
        self._initialize_storage()
    
    def _initialize_storage(self):
        """Initialize storage backend (Redis or in-memory)."""
        redis_url = os.getenv('REDIS_URL')
        
        if redis_url:
            try:
                import redis
                redis_client = redis.from_url(redis_url, decode_responses=False)
                # Test connection
                redis_client.ping()
                self._storage = RedisStorage(redis_client)
                logger.info("Redis storage initialized", redis_url=redis_url)
            except Exception as e:
                logger.warning(
                    "Failed to connect to Redis, falling back to memory storage",
                    error=str(e),
                    redis_url=redis_url
                )
                self._storage = MemoryStorage()
        else:
            logger.info("Redis URL not configured, using memory storage")
            self._storage = MemoryStorage()
    
    def get_idempotency_result(self, idempotency_key: str) -> IdempotencyResult:
        """
        Check idempotency key and return previous result if exists.
        
        Args:
            idempotency_key: Unique idempotency key
            
        Returns:
            IdempotencyResult: Result with exists flag and previous data
        """
        try:
            key = f"idempotency:{idempotency_key}"
            data = self._storage.get(key)
            
            if data:
                result = json.loads(data)
                return IdempotencyResult(exists=True, result=result)
            else:
                return IdempotencyResult(exists=False, result=None)
                
        except Exception as e:
            logger.error(
                "Failed to check idempotency",
                error=str(e),
                idempotency_key=idempotency_key
            )
            return IdempotencyResult(exists=False, result=None)
    
    def set_idempotency_result(
        self, 
        idempotency_key: str, 
        result: Dict[str, Any],
        expire_seconds: int = 3600
    ) -> bool:
        """
        Store result for idempotency key.
        
        Args:
            idempotency_key: Unique idempotency key
            result: Result data to store
            expire_seconds: Expiration time in seconds
            
        Returns:
            bool: Success status
        """
        try:
            key = f"idempotency:{idempotency_key}"
            data = json.dumps(result)
            return self._storage.set(key, data, expire_seconds)
            
        except Exception as e:
            logger.error(
                "Failed to set idempotency result",
                error=str(e),
                idempotency_key=idempotency_key
            )
            return False
    
    def save_processing_result(
        self, 
        job_id: str, 
        result: ProcessingResult,
        expire_seconds: int = 3600
    ) -> bool:
        """
        Save processing result for job ID.
        
        Args:
            job_id: Unique job identifier
            result: Processing result
            expire_seconds: Expiration time in seconds
            
        Returns:
            bool: Success status
        """
        try:
            key = f"result:{job_id}"
            data = result.model_dump_json()
            return self._storage.set(key, data, expire_seconds)
            
        except Exception as e:
            logger.error(
                "Failed to save processing result",
                error=str(e),
                job_id=job_id
            )
            return False
    
    def get_processing_result(self, job_id: str) -> Optional[ProcessingResult]:
        """
        Get processing result by job ID.
        
        Args:
            job_id: Unique job identifier
            
        Returns:
            ProcessingResult: Processing result if found, None otherwise
        """
        try:
            key = f"result:{job_id}"
            data = self._storage.get(key)
            
            if data:
                result_data = json.loads(data)
                return ProcessingResult(**result_data)
            else:
                return None
                
        except Exception as e:
            logger.error(
                "Failed to get processing result",
                error=str(e),
                job_id=job_id
            )
            return None


# Global storage manager instance
storage_manager = StorageManager()
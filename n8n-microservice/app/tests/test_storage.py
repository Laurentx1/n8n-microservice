"""Tests for storage functionality."""

import json
import pytest
from unittest.mock import Mock, patch
from datetime import datetime, timedelta

from app.storage import MemoryStorage, RedisStorage, StorageManager
from app.models import IdempotencyResult, ProcessingResult


class TestMemoryStorage:
    """Test in-memory storage implementation."""
    
    def test_set_and_get(self):
        """Test basic set and get operations."""
        storage = MemoryStorage()
        
        result = storage.set("test_key", "test_value", 3600)
        assert result is True
        
        value = storage.get("test_key")
        assert value == "test_value"
    
    def test_get_nonexistent_key(self):
        """Test getting a non-existent key."""
        storage = MemoryStorage()
        
        value = storage.get("nonexistent")
        assert value is None
    
    def test_exists(self):
        """Test key existence check."""
        storage = MemoryStorage()
        
        assert storage.exists("test_key") is False
        
        storage.set("test_key", "test_value")
        assert storage.exists("test_key") is True
    
    def test_delete(self):
        """Test key deletion."""
        storage = MemoryStorage()
        
        storage.set("test_key", "test_value")
        assert storage.exists("test_key") is True
        
        storage.delete("test_key")
        assert storage.exists("test_key") is False
    
    def test_expiration(self):
        """Test key expiration."""
        storage = MemoryStorage()
        
        # Set with 1 second expiration
        storage.set("test_key", "test_value", 1)
        assert storage.get("test_key") == "test_value"
        
        # Manually set expiry to past
        storage._expiry["test_key"] = datetime.utcnow() - timedelta(seconds=1)
        
        # Should return None due to expiration
        assert storage.get("test_key") is None
    
    def test_cleanup_expired(self):
        """Test expired key cleanup."""
        storage = MemoryStorage()
        
        # Add expired key
        storage.set("expired_key", "value", 1)
        storage._expiry["expired_key"] = datetime.utcnow() - timedelta(seconds=1)
        
        # Add valid key
        storage.set("valid_key", "value", 3600)
        
        # Cleanup should be triggered on any operation
        storage.get("valid_key")
        
        # Expired key should be cleaned up
        assert "expired_key" not in storage._data
        assert "valid_key" in storage._data


class TestRedisStorage:
    """Test Redis storage implementation."""
    
    @pytest.fixture
    def mock_redis(self):
        """Mock Redis client."""
        return Mock()
    
    @pytest.fixture
    def redis_storage(self, mock_redis):
        """Redis storage with mocked client."""
        return RedisStorage(mock_redis)
    
    def test_set_success(self, redis_storage, mock_redis):
        """Test successful set operation."""
        mock_redis.setex.return_value = True
        
        result = redis_storage.set("test_key", "test_value", 3600)
        
        assert result is True
        mock_redis.setex.assert_called_once_with("test_key", 3600, "test_value")
    
    def test_set_failure(self, redis_storage, mock_redis):
        """Test failed set operation."""
        mock_redis.setex.side_effect = Exception("Redis error")
        
        result = redis_storage.set("test_key", "test_value", 3600)
        
        assert result is False
    
    def test_get_success(self, redis_storage, mock_redis):
        """Test successful get operation."""
        mock_redis.get.return_value = b"test_value"
        
        result = redis_storage.get("test_key")
        
        assert result == "test_value"
        mock_redis.get.assert_called_once_with("test_key")
    
    def test_get_not_found(self, redis_storage, mock_redis):
        """Test get operation for non-existent key."""
        mock_redis.get.return_value = None
        
        result = redis_storage.get("test_key")
        
        assert result is None
    
    def test_get_failure(self, redis_storage, mock_redis):
        """Test failed get operation."""
        mock_redis.get.side_effect = Exception("Redis error")
        
        result = redis_storage.get("test_key")
        
        assert result is None
    
    def test_exists_true(self, redis_storage, mock_redis):
        """Test exists operation when key exists."""
        mock_redis.exists.return_value = 1
        
        result = redis_storage.exists("test_key")
        
        assert result is True
        mock_redis.exists.assert_called_once_with("test_key")
    
    def test_exists_false(self, redis_storage, mock_redis):
        """Test exists operation when key doesn't exist."""
        mock_redis.exists.return_value = 0
        
        result = redis_storage.exists("test_key")
        
        assert result is False
    
    def test_delete_success(self, redis_storage, mock_redis):
        """Test successful delete operation."""
        mock_redis.delete.return_value = 1
        
        result = redis_storage.delete("test_key")
        
        assert result is True
        mock_redis.delete.assert_called_once_with("test_key")


class TestStorageManager:
    """Test storage manager functionality."""
    
    @patch.dict('os.environ', {}, clear=True)
    def test_init_memory_storage_no_redis(self):
        """Test initialization with memory storage when Redis is not configured."""
        manager = StorageManager()
        
        assert isinstance(manager._storage, MemoryStorage)
    
    @patch.dict('os.environ', {'REDIS_URL': 'redis://localhost:6379/0'})
    @patch('app.storage.redis.from_url')
    def test_init_redis_storage_success(self, mock_redis_from_url):
        """Test successful Redis storage initialization."""
        mock_client = Mock()
        mock_redis_from_url.return_value = mock_client
        
        manager = StorageManager()
        
        assert isinstance(manager._storage, RedisStorage)
        mock_client.ping.assert_called_once()
    
    @patch.dict('os.environ', {'REDIS_URL': 'redis://localhost:6379/0'})
    @patch('app.storage.redis.from_url')
    def test_init_redis_storage_failure(self, mock_redis_from_url):
        """Test Redis storage initialization failure fallback to memory."""
        mock_redis_from_url.side_effect = Exception("Connection failed")
        
        manager = StorageManager()
        
        assert isinstance(manager._storage, MemoryStorage)
    
    def test_get_idempotency_result_exists(self):
        """Test getting existing idempotency result."""
        manager = StorageManager()
        manager._storage = Mock()
        
        # Mock storage returning data
        test_result = {"job_id": "test-job", "status": "completed"}
        manager._storage.get.return_value = json.dumps(test_result)
        
        result = manager.get_idempotency_result("test-key")
        
        assert result.exists is True
        assert result.result == test_result
        manager._storage.get.assert_called_once_with("idempotency:test-key")
    
    def test_get_idempotency_result_not_exists(self):
        """Test getting non-existent idempotency result."""
        manager = StorageManager()
        manager._storage = Mock()
        
        # Mock storage returning None
        manager._storage.get.return_value = None
        
        result = manager.get_idempotency_result("test-key")
        
        assert result.exists is False
        assert result.result is None
    
    def test_set_idempotency_result(self):
        """Test setting idempotency result."""
        manager = StorageManager()
        manager._storage = Mock()
        manager._storage.set.return_value = True
        
        test_result = {"job_id": "test-job", "status": "completed"}
        
        result = manager.set_idempotency_result("test-key", test_result, 3600)
        
        assert result is True
        manager._storage.set.assert_called_once_with(
            "idempotency:test-key",
            json.dumps(test_result),
            3600
        )
    
    def test_save_processing_result(self):
        """Test saving processing result."""
        manager = StorageManager()
        manager._storage = Mock()
        manager._storage.set.return_value = True
        
        processing_result = ProcessingResult(
            job_id="test-job",
            status="completed",
            result={"data": "processed"},
            started_at="2024-01-01T00:00:00Z"
        )
        
        result = manager.save_processing_result("test-job", processing_result)
        
        assert result is True
        manager._storage.set.assert_called_once_with(
            "result:test-job",
            processing_result.model_dump_json(),
            3600
        )
    
    def test_get_processing_result_exists(self):
        """Test getting existing processing result."""
        manager = StorageManager()
        manager._storage = Mock()
        
        # Mock storage returning data
        test_data = {
            "job_id": "test-job",
            "status": "completed",
            "result": {"data": "processed"},
            "started_at": "2024-01-01T00:00:00Z"
        }
        manager._storage.get.return_value = json.dumps(test_data)
        
        result = manager.get_processing_result("test-job")
        
        assert result is not None
        assert result.job_id == "test-job"
        assert result.status == "completed"
        manager._storage.get.assert_called_once_with("result:test-job")
    
    def test_get_processing_result_not_exists(self):
        """Test getting non-existent processing result."""
        manager = StorageManager()
        manager._storage = Mock()
        
        # Mock storage returning None
        manager._storage.get.return_value = None
        
        result = manager.get_processing_result("test-job")
        
        assert result is None
"""Tests for main FastAPI application."""

import os
import pytest
from unittest.mock import patch, AsyncMock
from fastapi.testclient import TestClient
import httpx
from httpx import ASGITransport

from app.main import app


@pytest.fixture
def test_client():
    """Create test client with environment variables set."""
    with patch.dict(os.environ, {
        "API_KEY": "test-api-key",
        "WEBHOOK_SECRET": "test-secret"
    }):
        return TestClient(app)


@pytest.fixture
def async_client():
    """Create async test client."""
    with patch.dict(os.environ, {
        "API_KEY": "test-api-key",
        "WEBHOOK_SECRET": "test-secret"
    }):
        return httpx.AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test"
        )


class TestHealthEndpoint:
    """Test health check endpoint."""
    
    def test_health_check(self, test_client):
        """Test health check endpoint."""
        response = test_client.get("/health")
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "timestamp" in data


class TestMetricsEndpoint:
    """Test metrics endpoint."""
    
    def test_metrics_endpoint(self, test_client):
        """Test Prometheus metrics endpoint."""
        response = test_client.get("/metrics")
        
        assert response.status_code == 200
        assert "text/plain" in response.headers["content-type"]


class TestWebhookEndpoint:
    """Test webhook endpoint."""
    
    @patch('app.main.data_processor.process_webhook_data')
    def test_webhook_valid_request(self, mock_processor, test_client):
        """Test webhook with valid request."""
        # Mock the background processor
        mock_processor.return_value = AsyncMock()
        
        payload = {
            "event_type": "order.created",
            "payload": {
                "order_id": "ORD-123",
                "customer": {"name": "John Doe"}
            }
        }
        
        response = test_client.post(
            "/webhook",
            json=payload,
            headers={"Authorization": "Bearer test-api-key"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "accepted"
        assert "job_id" in data
        assert data["message"] == "Processing in background"
    
    def test_webhook_invalid_api_key(self, test_client):
        """Test webhook with invalid API key."""
        payload = {
            "event_type": "order.created",
            "payload": {"order_id": "ORD-123"}
        }
        
        response = test_client.post(
            "/webhook",
            json=payload,
            headers={"Authorization": "Bearer wrong-key"}
        )
        
        assert response.status_code == 401
    
    def test_webhook_missing_api_key(self, test_client):
        """Test webhook without API key."""
        payload = {
            "event_type": "order.created",
            "payload": {"order_id": "ORD-123"}
        }
        
        response = test_client.post("/webhook", json=payload)
        
        assert response.status_code == 401
    
    def test_webhook_invalid_payload(self, test_client):
        """Test webhook with invalid payload."""
        payload = {
            "invalid_field": "value"
            # Missing required fields
        }
        
        response = test_client.post(
            "/webhook",
            json=payload,
            headers={"Authorization": "Bearer test-api-key"}
        )
        
        assert response.status_code == 422  # Validation error
    
    @patch('app.main.storage_manager.get_idempotency_result')
    def test_webhook_idempotency(self, mock_idempotency, test_client):
        """Test webhook idempotency handling."""
        from app.models import IdempotencyResult
        
        # Mock existing idempotency result
        mock_idempotency.return_value = IdempotencyResult(
            exists=True,
            result={
                "status": "accepted",
                "job_id": "existing-job-id",
                "message": "Processing in background"
            }
        )
        
        payload = {
            "event_type": "order.created",
            "payload": {"order_id": "ORD-123"}
        }
        
        response = test_client.post(
            "/webhook",
            json=payload,
            headers={
                "Authorization": "Bearer test-api-key",
                "X-Idempotency-Key": "test-idempotency-key"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "duplicate"
        assert data["job_id"] == "existing-job-id"


class TestRunTaskEndpoint:
    """Test direct task execution endpoint."""
    
    @patch('app.main.data_processor.process_direct_task')
    def test_run_task_valid_request(self, mock_processor, test_client):
        """Test run-task with valid request."""
        mock_processor.return_value = AsyncMock()
        
        payload = {
            "task_type": "data.process",
            "data": {"key": "value"}
        }
        
        response = test_client.post(
            "/run-task",
            json=payload,
            headers={"Authorization": "Bearer test-api-key"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "accepted"
        assert "job_id" in data
        assert data["message"] == "Task processing in background"
    
    def test_run_task_invalid_api_key(self, test_client):
        """Test run-task with invalid API key."""
        payload = {
            "task_type": "data.process",
            "data": {"key": "value"}
        }
        
        response = test_client.post(
            "/run-task",
            json=payload,
            headers={"Authorization": "Bearer wrong-key"}
        )
        
        assert response.status_code == 401


class TestResultsEndpoint:
    """Test results retrieval endpoint."""
    
    @patch('app.main.storage_manager.get_processing_result')
    def test_get_results_found(self, mock_get_result, test_client):
        """Test getting results when job exists."""
        from app.models import ProcessingResult
        
        mock_result = ProcessingResult(
            job_id="test-job-id",
            status="completed",
            result={"output": "processed data"},
            started_at="2024-01-01T00:00:00Z",
            completed_at="2024-01-01T00:00:10Z"
        )
        mock_get_result.return_value = mock_result
        
        response = test_client.get(
            "/results/test-job-id",
            headers={"Authorization": "Bearer test-api-key"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["job_id"] == "test-job-id"
        assert data["status"] == "completed"
    
    @patch('app.main.storage_manager.get_processing_result')
    def test_get_results_not_found(self, mock_get_result, test_client):
        """Test getting results when job doesn't exist."""
        mock_get_result.return_value = None
        
        response = test_client.get(
            "/results/nonexistent-job-id",
            headers={"Authorization": "Bearer test-api-key"}
        )
        
        assert response.status_code == 404
    
    def test_get_results_invalid_api_key(self, test_client):
        """Test getting results with invalid API key."""
        response = test_client.get(
            "/results/test-job-id",
            headers={"Authorization": "Bearer wrong-key"}
        )
        
        assert response.status_code == 401


class TestMiddleware:
    """Test middleware functionality."""
    
    def test_correlation_id_header(self, test_client):
        """Test correlation ID handling in middleware."""
        response = test_client.get("/health")
        
        assert response.status_code == 200
        assert "X-Correlation-Id" in response.headers
    
    def test_custom_correlation_id(self, test_client):
        """Test custom correlation ID preservation."""
        custom_correlation_id = "custom-correlation-123"
        
        response = test_client.get(
            "/health",
            headers={"X-Correlation-Id": custom_correlation_id}
        )
        
        assert response.status_code == 200
        assert response.headers["X-Correlation-Id"] == custom_correlation_id
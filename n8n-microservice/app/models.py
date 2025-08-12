"""Pydantic models for request/response validation."""

from typing import Any, Dict, Optional
from pydantic import BaseModel, Field


class WebhookRequest(BaseModel):
    """Main webhook request model."""
    event_type: str = Field(..., description="Type of event being processed")
    payload: Dict[str, Any] = Field(..., description="Event payload data")
    callback_url: Optional[str] = Field(None, description="URL to call back with results")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Additional metadata")


class WebhookResponse(BaseModel):
    """Webhook response model."""
    status: str = Field(..., description="Processing status")
    job_id: str = Field(..., description="Unique job identifier")
    message: str = Field(..., description="Human readable message")


class EnrichedData(BaseModel):
    """Model for enriched data after processing."""
    original_payload: Dict[str, Any] = Field(..., description="Original event payload")
    enriched_data: Dict[str, Any] = Field(..., description="Enriched information")
    processed_at: str = Field(..., description="ISO timestamp of processing")


class CallbackPayload(BaseModel):
    """Model for callback payload sent to external services."""
    job_id: str = Field(..., description="Job identifier")
    status: str = Field(..., description="Final processing status")
    result: Optional[Dict[str, Any]] = Field(None, description="Processing result")
    error: Optional[str] = Field(None, description="Error message if failed")


class HealthResponse(BaseModel):
    """Health check response model."""
    status: str = Field(..., description="Service status")
    timestamp: str = Field(..., description="Current timestamp")


class TaskRequest(BaseModel):
    """Direct task execution request model."""
    task_type: str = Field(..., description="Type of task to execute")
    data: Dict[str, Any] = Field(..., description="Task data")
    callback_url: Optional[str] = Field(None, description="Optional callback URL")


class IdempotencyResult(BaseModel):
    """Idempotency check result."""
    exists: bool = Field(..., description="Whether key already exists")
    result: Optional[Dict[str, Any]] = Field(None, description="Previous result if exists")


class ProcessingResult(BaseModel):
    """Background processing result."""
    job_id: str = Field(..., description="Job identifier")
    status: str = Field(..., description="Processing status")
    result: Optional[Dict[str, Any]] = Field(None, description="Processing result")
    error: Optional[str] = Field(None, description="Error message if failed")
    started_at: str = Field(..., description="Processing start time")
    completed_at: Optional[str] = Field(None, description="Processing completion time")
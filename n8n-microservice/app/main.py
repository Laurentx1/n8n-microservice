"""Main FastAPI application."""

import os
import structlog
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import (
    FastAPI, 
    Request, 
    Response, 
    BackgroundTasks, 
    Depends, 
    HTTPException,
    status
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
import uvicorn

from .models import (
    WebhookRequest,
    WebhookResponse,
    TaskRequest,
    HealthResponse
)
from .auth import get_webhook_auth_dependency, get_api_key_dependency
from .worker import data_processor
from .storage import storage_manager
from .utils import (
    generate_job_id,
    extract_correlation_id,
    get_current_timestamp,
    setup_logging
)


# Configure structured logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer()
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()

# Prometheus metrics
REQUEST_COUNT = Counter(
    'requests_total',
    'Total number of requests',
    ['method', 'endpoint', 'status_code']
)

REQUEST_DURATION = Histogram(
    'processing_duration_seconds',
    'Request processing duration in seconds',
    ['method', 'endpoint']
)

WEBHOOK_PROCESSED = Counter(
    'webhooks_processed_total',
    'Total number of webhooks processed',
    ['event_type', 'status']
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    logger.info("Starting n8n microservice")
    
    # Startup logic here if needed
    yield
    
    logger.info("Shutting down n8n microservice")


# Create FastAPI app
app = FastAPI(
    title="n8n Integration Microservice",
    description="Async microservice for n8n webhook processing with enrichment and external API integration",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def logging_middleware(request: Request, call_next):
    """Middleware for request logging and metrics."""
    # Extract correlation ID
    correlation_id = extract_correlation_id(dict(request.headers))
    if not correlation_id:
        correlation_id = generate_job_id()
    
    # Setup logging context
    request_logger = setup_logging(correlation_id=correlation_id)
    
    # Log request start
    request_logger.info(
        "Request started",
        method=request.method,
        url=str(request.url),
        user_agent=request.headers.get("user-agent", ""),
    )
    
    # Process request
    start_time = REQUEST_DURATION.labels(
        method=request.method,
        endpoint=request.url.path
    ).time()
    
    try:
        response = await call_next(request)
        
        # Record metrics
        REQUEST_COUNT.labels(
            method=request.method,
            endpoint=request.url.path,
            status_code=response.status_code
        ).inc()
        
        # Log response
        request_logger.info(
            "Request completed",
            status_code=response.status_code,
            correlation_id=correlation_id
        )
        
        # Add correlation ID to response headers
        response.headers["X-Correlation-Id"] = correlation_id
        
        return response
        
    except Exception as e:
        # Record error metrics
        REQUEST_COUNT.labels(
            method=request.method,
            endpoint=request.url.path,
            status_code=500
        ).inc()
        
        request_logger.error(
            "Request failed",
            error=str(e),
            correlation_id=correlation_id
        )
        
        raise
    
    finally:
        start_time.observe()


@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint."""
    return HealthResponse(
        status="healthy",
        timestamp=get_current_timestamp()
    )


@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint."""
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )


@app.post("/webhook", response_model=WebhookResponse)
async def webhook_handler(
    request: Request,
    webhook_data: WebhookRequest,
    background_tasks: BackgroundTasks,
    _auth: bool = Depends(get_webhook_auth_dependency())
):
    """
    Main webhook endpoint for n8n integration.
    
    Validates authentication, checks idempotency, and processes data in background.
    """
    # Extract headers
    correlation_id = extract_correlation_id(dict(request.headers))
    idempotency_key = request.headers.get('X-Idempotency-Key')
    
    request_logger = setup_logging(correlation_id=correlation_id)
    
    # Generate job ID
    job_id = generate_job_id()
    
    request_logger.info(
        "Webhook request received",
        job_id=job_id,
        event_type=webhook_data.event_type,
        has_callback_url=bool(webhook_data.callback_url),
        has_idempotency_key=bool(idempotency_key)
    )
    
    # Check idempotency if key provided
    if idempotency_key:
        idempotency_result = storage_manager.get_idempotency_result(idempotency_key)
        if idempotency_result.exists:
            request_logger.info(
                "Returning cached result due to idempotency",
                idempotency_key=idempotency_key
            )
            
            return WebhookResponse(
                status="duplicate",
                job_id=idempotency_result.result.get('job_id', job_id),
                message="Request already processed (idempotent)"
            )
    
    # Prepare response
    response = WebhookResponse(
        status="accepted",
        job_id=job_id,
        message="Processing in background"
    )
    
    # Store idempotency result if key provided
    if idempotency_key:
        storage_manager.set_idempotency_result(
            idempotency_key,
            response.model_dump()
        )
    
    # Add background processing task
    background_tasks.add_task(
        process_webhook_background,
        job_id,
        webhook_data,
        correlation_id
    )
    
    # Record metrics
    WEBHOOK_PROCESSED.labels(
        event_type=webhook_data.event_type,
        status="accepted"
    ).inc()
    
    request_logger.info(
        "Webhook accepted for background processing",
        job_id=job_id
    )
    
    return response


@app.post("/run-task", response_model=WebhookResponse)
async def run_task_handler(
    request: Request,
    task_data: TaskRequest,
    background_tasks: BackgroundTasks,
    _auth: bool = Depends(get_api_key_dependency())
):
    """
    Direct task execution endpoint (bypasses webhook validation).
    """
    correlation_id = extract_correlation_id(dict(request.headers))
    job_id = generate_job_id()
    
    request_logger = setup_logging(correlation_id=correlation_id)
    
    request_logger.info(
        "Direct task execution request received",
        job_id=job_id,
        task_type=task_data.task_type
    )
    
    # Add background processing task
    background_tasks.add_task(
        process_task_background,
        job_id,
        task_data.task_type,
        task_data.data,
        task_data.callback_url,
        correlation_id
    )
    
    response = WebhookResponse(
        status="accepted",
        job_id=job_id,
        message="Task processing in background"
    )
    
    request_logger.info(
        "Task accepted for background processing",
        job_id=job_id
    )
    
    return response


@app.get("/results/{job_id}")
async def get_processing_result(
    job_id: str,
    _auth: bool = Depends(get_api_key_dependency())
):
    """
    Get processing result by job ID.
    """
    result = storage_manager.get_processing_result(job_id)
    
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job result not found"
        )
    
    return result.model_dump()


async def process_webhook_background(
    job_id: str,
    webhook_data: WebhookRequest,
    correlation_id: Optional[str] = None
):
    """Background task for processing webhook data."""
    try:
        result = await data_processor.process_webhook_data(
            job_id=job_id,
            request_data=webhook_data,
            correlation_id=correlation_id
        )
        
        # Record success metrics
        WEBHOOK_PROCESSED.labels(
            event_type=webhook_data.event_type,
            status=result.status
        ).inc()
        
    except Exception as e:
        # Record failure metrics
        WEBHOOK_PROCESSED.labels(
            event_type=webhook_data.event_type,
            status="failed"
        ).inc()
        
        logger.error(
            "Background webhook processing failed",
            job_id=job_id,
            error=str(e),
            correlation_id=correlation_id
        )


async def process_task_background(
    job_id: str,
    task_type: str,
    data: dict,
    callback_url: Optional[str] = None,
    correlation_id: Optional[str] = None
):
    """Background task for processing direct tasks."""
    try:
        await data_processor.process_direct_task(
            job_id=job_id,
            task_type=task_type,
            data=data,
            callback_url=callback_url,
            correlation_id=correlation_id
        )
        
    except Exception as e:
        logger.error(
            "Background task processing failed",
            job_id=job_id,
            task_type=task_type,
            error=str(e),
            correlation_id=correlation_id
        )


if __name__ == "__main__":
    # Configuration from environment
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    log_level = os.getenv("LOG_LEVEL", "info")
    
    uvicorn.run(
        "app.main:app",
        host=host,
        port=port,
        log_level=log_level,
        reload=os.getenv("DEBUG", "false").lower() == "true"
    )
# n8n Integration Microservice

A robust, asynchronous Python microservice designed for seamless integration with n8n workflows. This service provides webhook processing, data enrichment, external API integration, and comprehensive observability features.

## 🚀 Features

- **Async Processing**: Built with FastAPI and asyncio for high performance
- **n8n Integration**: Designed specifically for n8n webhook workflows
- **Authentication**: API key and HMAC signature validation
- **Idempotency**: Prevent duplicate processing with idempotency keys
- **Data Enrichment**: Extensible data enrichment pipeline
- **External API Integration**: Robust HTTP client with retry logic
- **Observability**: Structured logging, Prometheus metrics, correlation ID tracing
- **Storage**: Redis support with in-memory fallback
- **Testing**: Comprehensive test suite with 80%+ coverage
- **Docker Support**: Production-ready containerization

## 📋 Requirements

- Python 3.11+
- Redis (optional, falls back to in-memory storage)
- Docker & Docker Compose (optional)

## 🛠️ Installation

### Local Development

1. **Clone the repository**
```bash
git clone <repository-url>
cd n8n-microservice
```

2. **Create virtual environment**
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. **Install dependencies**
```bash
pip install -r requirements.txt
pip install -r requirements-dev.txt  # For development
```

4. **Configure environment**
```bash
cp .env.example .env
# Edit .env with your configuration
```

5. **Run the service**
```bash
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Docker Deployment

1. **Using Docker Compose (Recommended)**
```bash
# Copy environment file
cp .env.example .env
# Edit .env with your configuration

# Start all services
docker-compose up -d

# With monitoring (Prometheus + Grafana)
docker-compose --profile monitoring up -d
```

2. **Using Docker only**
```bash
# Build image
docker build -t n8n-microservice .

# Run container
docker run -d \
  -p 8000:8000 \
  -e API_KEY=your-secret-key \
  --name n8n-microservice \
  n8n-microservice
```

## ⚙️ Configuration

### Environment Variables

| Variable | Description | Required | Default |
|----------|-------------|----------|---------|
| `API_KEY` | API key for authentication | ✅ | - |
| `WEBHOOK_SECRET` | HMAC secret for signature validation | ❌ | - |
| `REDIS_URL` | Redis connection URL | ❌ | - |
| `EXTERNAL_API_KEY` | External API authentication key | ❌ | - |
| `EXTERNAL_API_BASE_URL` | Base URL for external API | ❌ | https://jsonplaceholder.typicode.com |
| `RETRY_ATTEMPTS` | Number of retry attempts | ❌ | 5 |
| `RETRY_BACKOFF_FACTOR` | Exponential backoff factor | ❌ | 2 |
| `LOG_LEVEL` | Logging level (debug/info/warning/error) | ❌ | info |
| `HOST` | Server host | ❌ | 0.0.0.0 |
| `PORT` | Server port | ❌ | 8000 |

## 🔌 API Endpoints

### Core Endpoints

#### `POST /webhook`
Main webhook endpoint for n8n integration.

**Headers:**
- `Authorization: Bearer <API_KEY>` (required)
- `X-Signature: sha256=<hmac>` (optional, if WEBHOOK_SECRET is set)
- `X-Idempotency-Key: <uuid>` (optional, for duplicate prevention)
- `X-Correlation-Id: <uuid>` (optional, for request tracing)

**Request Body:**
```json
{
  "event_type": "order.created",
  "payload": {
    "order_id": "ORD-123",
    "customer": {
      "name": "John Doe",
      "email": "john@example.com"
    }
  },
  "callback_url": "https://your-n8n-instance.com/webhook/callback",
  "metadata": {
    "source": "ecommerce-system"
  }
}
```

**Response:**
```json
{
  "status": "accepted",
  "job_id": "123e4567-e89b-12d3-a456-426614174000",
  "message": "Processing in background"
}
```

#### `POST /run-task`
Direct task execution endpoint (bypasses webhook validation).

**Headers:**
- `Authorization: Bearer <API_KEY>` (required)

**Request Body:**
```json
{
  "task_type": "data.process",
  "data": {
    "input": "data to process"
  },
  "callback_url": "https://callback-url.com/webhook"
}
```

#### `GET /results/{job_id}`
Get processing results by job ID.

**Headers:**
- `Authorization: Bearer <API_KEY>` (required)

**Response:**
```json
{
  "job_id": "123e4567-e89b-12d3-a456-426614174000",
  "status": "completed",
  "result": {
    "enriched_data": {...},
    "transformed_data": {...},
    "external_api_response": {...}
  },
  "started_at": "2024-01-01T12:00:00Z",
  "completed_at": "2024-01-01T12:00:10Z"
}
```

### Utility Endpoints

#### `GET /health`
Health check endpoint.

```json
{
  "status": "healthy",
  "timestamp": "2024-01-01T12:00:00Z"
}
```

#### `GET /metrics`
Prometheus metrics endpoint.

## 🧪 Testing

### Run Tests
```bash
# Install development dependencies
pip install -r requirements-dev.txt

# Run all tests
pytest

# Run with coverage
pytest --cov=app --cov-report=html

# Run specific test categories
pytest -m unit      # Unit tests only
pytest -m integration  # Integration tests only
```

### Test Coverage
The project maintains 80%+ test coverage with comprehensive unit and integration tests.

## 🔄 Processing Pipeline

1. **Authentication**: Validate API key and optional HMAC signature
2. **Idempotency Check**: Prevent duplicate processing
3. **Background Processing**:
   - Data enrichment via external API calls
   - Data transformation based on business logic
   - External API integration with retry logic
   - Callback notification (if callback_url provided)
4. **Result Storage**: Store results for later retrieval

## 📊 Observability

### Structured Logging
All logs are structured in JSON format with correlation IDs for tracing:

```json
{
  "timestamp": "2024-01-01T12:00:00Z",
  "level": "info",
  "logger": "app.worker",
  "correlation_id": "abc-123-def",
  "job_id": "job-456-789",
  "message": "Processing webhook data",
  "event_type": "order.created"
}
```

### Prometheus Metrics
- `requests_total`: Total HTTP requests
- `processing_duration_seconds`: Request processing time
- `webhooks_processed_total`: Webhook processing status

### Health Monitoring
- Health check endpoint at `/health`
- Docker health checks configured
- Graceful shutdown handling

## 🔧 Development

### Code Quality
```bash
# Format code
black app/
isort app/

# Type checking
mypy app/

# Linting
flake8 app/
```

### Project Structure
```
app/
├── main.py              # FastAPI application
├── models.py            # Pydantic models
├── auth.py              # Authentication logic
├── worker.py            # Background processing
├── storage.py           # Storage abstraction
├── client.py            # HTTP client with retries
├── utils.py             # Utility functions
└── tests/               # Test suite
    ├── test_main.py
    ├── test_auth.py
    ├── test_worker.py
    └── ...
```

## 🐳 Docker Configuration

### Services
- **app**: Main application service
- **redis**: Redis for storage and idempotency
- **prometheus**: Metrics collection (optional)
- **grafana**: Metrics visualization (optional)

### Production Considerations
- Multi-stage Docker build for optimization
- Non-root user for security
- Health checks configured
- Resource limits recommended
- Persistent storage for Redis

## 🔒 Security

### Authentication Methods
1. **API Key**: Bearer token or X-API-Key header
2. **HMAC Signature**: Optional webhook signature validation

### Security Best Practices
- All secrets via environment variables
- No secrets in logs (automatic sanitization)
- Non-root container user
- Input validation with Pydantic
- Rate limiting ready (can be added with middleware)

## 🚀 Production Deployment

### Recommended Setup
1. **Load Balancer**: Nginx or cloud load balancer
2. **Container Orchestration**: Docker Compose or Kubernetes
3. **Monitoring**: Prometheus + Grafana
4. **Logging**: ELK stack or cloud logging
5. **Storage**: Redis cluster for high availability

### Scaling Considerations
- Stateless design enables horizontal scaling
- Redis can be clustered for high availability
- Background tasks are async and non-blocking
- Consider adding message queue for high-volume scenarios

## 📝 Examples

### cURL Examples

**Basic webhook call:**
```bash
curl -X POST "http://localhost:8000/webhook" \
  -H "Authorization: Bearer your-api-key" \
  -H "Content-Type: application/json" \
  -d '{
    "event_type": "order.created",
    "payload": {
      "order_id": "ORD-123",
      "customer": {"name": "John Doe"}
    }
  }'
```

**With idempotency:**
```bash
curl -X POST "http://localhost:8000/webhook" \
  -H "Authorization: Bearer your-api-key" \
  -H "X-Idempotency-Key: 123e4567-e89b-12d3-a456-426614174000" \
  -H "Content-Type: application/json" \
  -d '{
    "event_type": "user.updated",
    "payload": {"user_id": "USER-456"},
    "callback_url": "https://your-n8n.com/webhook/callback"
  }'
```

**Check results:**
```bash
curl -X GET "http://localhost:8000/results/job-id-here" \
  -H "Authorization: Bearer your-api-key"
```

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make changes with tests
4. Ensure all tests pass
5. Submit a pull request

## 📄 License

This project is licensed under the MIT License - see the LICENSE file for details.

## 🆘 Support

For issues and questions:
1. Check the documentation
2. Review existing issues
3. Create a new issue with detailed information
4. Include logs and configuration (without secrets)

## 🔗 Related Documentation

- [n8n Integration Guide](./n8n-example.md)
- [API Reference](http://localhost:8000/docs) (when running)
- [FastAPI Documentation](https://fastapi.tiangolo.com/)
- [Docker Documentation](https://docs.docker.com/)
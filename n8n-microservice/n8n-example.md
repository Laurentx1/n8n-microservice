# n8n Integration Guide

This guide provides step-by-step instructions for integrating the Python microservice with n8n workflows.

## 🎯 Integration Patterns

There are two main patterns for integration:

1. **n8n → Microservice**: n8n sends data to the microservice for processing
2. **Microservice → n8n**: Microservice processes data and sends results back to n8n

## 📋 Prerequisites

1. **Running Microservice**: Ensure your Python microservice is running and accessible
2. **n8n Instance**: Have n8n running (local, cloud, or self-hosted)
3. **API Key**: Configure the `API_KEY` in your microservice environment
4. **Network Access**: Ensure n8n can reach your microservice and vice versa

## 🔄 Pattern 1: n8n → Microservice (Fire and Forget)

### Step 1: Create Webhook Node

1. In n8n, create a new workflow
2. Add an **HTTP Request** node
3. Configure the node:
   - **Method**: POST
   - **URL**: `http://your-microservice:8000/webhook`
   - **Authentication**: None (we'll use headers)
   - **Send Headers**: Yes

### Step 2: Configure Headers

Add these headers to the HTTP Request node:

```json
{
  "Authorization": "Bearer {{ $env.MICROSERVICE_API_KEY }}",
  "Content-Type": "application/json",
  "X-Correlation-Id": "{{ $workflow.id }}-{{ $execution.id }}"
}
```

### Step 3: Configure Request Body

Set the body type to "Raw (JSON)" and use:

```json
{
  "event_type": "{{ $json.event_type || 'n8n.workflow' }}",
  "payload": {{ $json }},
  "metadata": {
    "workflow_id": "{{ $workflow.id }}",
    "execution_id": "{{ $execution.id }}",
    "node_name": "{{ $node.name }}"
  }
}
```

### Step 4: Handle Response

Add a **Set** node after the HTTP Request to process the response:

```json
{
  "job_id": "{{ $json.job_id }}",
  "status": "{{ $json.status }}",
  "processing_message": "{{ $json.message }}"
}
```

## 🔁 Pattern 2: n8n → Microservice → n8n (With Callback)

### Step 1: Create Webhook Receiver

1. Add a **Webhook** node to your workflow
2. Set HTTP Method to **POST**
3. Note the webhook URL (e.g., `http://your-n8n:5678/webhook/callback-uuid`)

### Step 2: Create HTTP Request with Callback

Follow Pattern 1 steps, but modify the request body to include callback URL:

```json
{
  "event_type": "{{ $json.event_type || 'n8n.workflow' }}",
  "payload": {{ $json }},
  "callback_url": "http://your-n8n:5678/webhook/callback-uuid",
  "metadata": {
    "workflow_id": "{{ $workflow.id }}",
    "execution_id": "{{ $execution.id }}"
  }
}
```

### Step 3: Process Callback Response

Connect the **Webhook** node to process the callback:

1. Add a **Switch** node to check the status:
   - **Condition 1**: `{{ $json.status === 'completed' }}`
   - **Condition 2**: `{{ $json.status === 'failed' }}`

2. Handle successful processing:
   - Add **Set** node for success path
   - Extract and format the result data

3. Handle failed processing:
   - Add **Set** node for error path
   - Log error information

## 🔧 Advanced Configuration

### Using Environment Variables

Set these environment variables in your n8n instance:

```bash
MICROSERVICE_API_KEY=your-secret-api-key
MICROSERVICE_BASE_URL=http://your-microservice:8000
```

### Idempotency Support

For workflows that might retry, add idempotency:

```json
{
  "headers": {
    "Authorization": "Bearer {{ $env.MICROSERVICE_API_KEY }}",
    "X-Idempotency-Key": "{{ $workflow.id }}-{{ $execution.id }}-{{ $runIndex }}"
  }
}
```

### Error Handling

Add error handling to your HTTP Request node:

1. **On Error**: Continue
2. Add **IF** node to check for errors:
   ```javascript
   {{ $node["HTTP Request"].json.error !== undefined }}
   ```

3. Handle different error scenarios:
   - Authentication errors (401)
   - Validation errors (422)
   - Server errors (500)

## 📊 Monitoring Integration

### Correlation ID Tracking

Always include correlation IDs for better traceability:

```json
{
  "headers": {
    "X-Correlation-Id": "n8n-{{ $workflow.id }}-{{ $execution.id }}"
  }
}
```

### Status Checking

Create a separate workflow to check job status:

1. **HTTP Request** to `GET /results/{job_id}`
2. **Schedule Trigger** to run periodically
3. **Switch** node to handle different statuses

## 🚀 Example Workflows

### Example 1: Order Processing

```json
{
  "nodes": [
    {
      "parameters": {
        "httpMethod": "POST",
        "url": "{{ $env.MICROSERVICE_BASE_URL }}/webhook",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            {
              "name": "Authorization",
              "value": "Bearer {{ $env.MICROSERVICE_API_KEY }}"
            },
            {
              "name": "X-Correlation-Id",
              "value": "order-{{ $json.order_id }}"
            }
          ]
        },
        "sendBody": true,
        "bodyContentType": "raw",
        "rawBody": "{\n  \"event_type\": \"order.created\",\n  \"payload\": {{ $json }},\n  \"callback_url\": \"{{ $env.N8N_WEBHOOK_URL }}/order-processed\"\n}"
      },
      "name": "Send to Microservice",
      "type": "n8n-nodes-base.httpRequest",
      "typeVersion": 3,
      "position": [720, 300]
    }
  ]
}
```

### Example 2: User Data Enrichment

```json
{
  "event_type": "user.enrich",
  "payload": {
    "user_id": "{{ $json.user_id }}",
    "email": "{{ $json.email }}",
    "signup_date": "{{ $json.created_at }}"
  },
  "callback_url": "{{ $env.N8N_WEBHOOK_URL }}/user-enriched",
  "metadata": {
    "source": "user_registration",
    "workflow": "user_onboarding"
  }
}
```

## 🔒 Security Best Practices

### API Key Management

1. **Environment Variables**: Store API keys in n8n environment variables
2. **Credential Management**: Use n8n's credential system for sensitive data
3. **HTTPS**: Always use HTTPS in production

### Network Security

1. **Firewalls**: Configure proper firewall rules
2. **VPN/Private Networks**: Use private networks when possible
3. **IP Whitelisting**: Restrict access by IP if needed

## 🐛 Troubleshooting

### Common Issues

1. **401 Unauthorized**
   - Check API key configuration
   - Verify header format: `Bearer <key>`

2. **422 Validation Error**
   - Check request body structure
   - Ensure required fields are present

3. **Connection Refused**
   - Verify microservice is running
   - Check network connectivity
   - Confirm port and hostname

### Debug Mode

Enable debug logging in n8n to see detailed request/response data:

```bash
export N8N_LOG_LEVEL=debug
```

### Testing Connectivity

Test from n8n server:

```bash
# Test health endpoint
curl -v http://your-microservice:8000/health

# Test webhook endpoint
curl -X POST http://your-microservice:8000/webhook \
  -H "Authorization: Bearer test-key" \
  -H "Content-Type: application/json" \
  -d '{"event_type": "test", "payload": {"test": true}}'
```

## 📈 Performance Optimization

### Batch Processing

For high-volume scenarios, consider batching:

```json
{
  "event_type": "batch.process",
  "payload": {
    "items": "{{ $json.items }}",
    "batch_size": 100
  }
}
```

### Async Processing

Use callbacks for long-running processes:
- Set reasonable timeouts on HTTP Request nodes
- Always use callback URLs for processing > 30 seconds
- Implement retry logic for failed callbacks

### Caching

Leverage idempotency for caching:
- Use consistent idempotency keys
- Cache results in the microservice
- Implement cache invalidation strategies

## 🔄 Workflow Templates

### Template 1: Simple Data Processing

```json
{
  "name": "Simple Data Processing",
  "nodes": [
    {
      "parameters": {
        "url": "={{ $env.MICROSERVICE_BASE_URL }}/webhook",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            {
              "name": "Authorization",
              "value": "=Bearer {{ $env.MICROSERVICE_API_KEY }}"
            }
          ]
        },
        "sendBody": true,
        "body": {
          "event_type": "data.process",
          "payload": "={{ $json }}"
        }
      },
      "name": "Process Data",
      "type": "n8n-nodes-base.httpRequest"
    }
  ]
}
```

### Template 2: Order Fulfillment with Callback

```json
{
  "name": "Order Fulfillment",
  "nodes": [
    {
      "parameters": {
        "url": "={{ $env.MICROSERVICE_BASE_URL }}/webhook",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            {
              "name": "Authorization",
              "value": "=Bearer {{ $env.MICROSERVICE_API_KEY }}"
            },
            {
              "name": "X-Idempotency-Key",
              "value": "=order-{{ $json.order_id }}"
            }
          ]
        },
        "sendBody": true,
        "body": {
          "event_type": "order.fulfill",
          "payload": "={{ $json }}",
          "callback_url": "={{ $node.webhook.context.webhookUrl }}"
        }
      },
      "name": "Send Order for Processing",
      "type": "n8n-nodes-base.httpRequest"
    },
    {
      "parameters": {
        "httpMethod": "POST",
        "path": "order-processed"
      },
      "name": "Receive Fulfillment Result",
      "type": "n8n-nodes-base.webhook"
    }
  ]
}
```

## 🎯 Next Steps

1. **Import Workflow**: Use the provided JSON templates
2. **Configure Environment**: Set up your environment variables
3. **Test Integration**: Start with simple test data
4. **Monitor Logs**: Check both n8n and microservice logs
5. **Scale Up**: Add error handling and monitoring

For more examples and updates, check the repository's `examples/` directory.
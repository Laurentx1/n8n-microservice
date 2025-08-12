"""Background worker for processing webhook requests."""

import structlog
from typing import Any, Dict, Optional
from datetime import datetime, timezone

from .models import (
    WebhookRequest, 
    EnrichedData, 
    CallbackPayload, 
    ProcessingResult
)
from .client import http_client
from .storage import storage_manager
from .utils import get_current_timestamp, setup_logging


logger = structlog.get_logger()


class DataProcessor:
    """Main data processor for background tasks."""
    
    def __init__(self):
        self.http_client = http_client
        self.storage = storage_manager
    
    def transform_data(self, enriched_data: EnrichedData) -> Dict[str, Any]:
        """
        Transform enriched data into final format.
        
        This is where you would implement your business logic
        to transform the enriched data according to your requirements.
        
        Args:
            enriched_data: Enriched data object
            
        Returns:
            dict: Transformed data ready for external API
        """
        try:
            original = enriched_data.original_payload
            enriched = enriched_data.enriched_data
            
            # Example transformation logic
            transformed = {
                'event': {
                    'type': original.get('event_type', 'unknown'),
                    'timestamp': enriched_data.processed_at,
                    'source': 'n8n-microservice'
                },
                'data': original.get('payload', {}),
                'metadata': {
                    'processing_timestamp': enriched_data.processed_at,
                    'enrichment_applied': True,
                    'enriched_fields': list(enriched.keys())
                }
            }
            
            # Add enriched data
            if 'user_profile' in enriched:
                transformed['user'] = enriched['user_profile']
            
            # Add any additional transformations based on event type
            event_type = original.get('event_type', '')
            if event_type.startswith('order.'):
                transformed['order_processing'] = True
                # Add order-specific transformations
            elif event_type.startswith('user.'):
                transformed['user_event'] = True
                # Add user-specific transformations
            
            logger.info(
                "Data transformation completed",
                event_type=event_type,
                transformed_keys=list(transformed.keys())
            )
            
            return transformed
            
        except Exception as e:
            logger.error(
                "Data transformation failed",
                error=str(e),
                enriched_data_keys=list(enriched_data.enriched_data.keys())
            )
            # Return basic transformation on failure
            return {
                'event': {
                    'type': enriched_data.original_payload.get('event_type', 'unknown'),
                    'timestamp': enriched_data.processed_at,
                    'source': 'n8n-microservice'
                },
                'data': enriched_data.original_payload.get('payload', {}),
                'transformation_status': 'failed',
                'error': str(e)
            }
    
    async def process_webhook_data(
        self,
        job_id: str,
        request_data: WebhookRequest,
        correlation_id: Optional[str] = None
    ) -> ProcessingResult:
        """
        Process webhook data through the complete pipeline.
        
        Args:
            job_id: Unique job identifier
            request_data: Original webhook request
            correlation_id: Optional correlation ID for tracing
            
        Returns:
            ProcessingResult: Complete processing result
        """
        task_logger = setup_logging(correlation_id=correlation_id, job_id=job_id)
        started_at = get_current_timestamp()
        
        try:
            task_logger.info(
                "Starting background processing",
                event_type=request_data.event_type
            )
            
            # Step 1: Enrich data
            task_logger.info("Step 1: Enriching data")
            enriched_data = await self.http_client.enrich_data({
                'event_type': request_data.event_type,
                'payload': request_data.payload,
                'metadata': request_data.metadata
            })
            
            # Create enriched data model
            enriched_model = EnrichedData(
                original_payload={'event_type': request_data.event_type, 'payload': request_data.payload},
                enriched_data=enriched_data,
                processed_at=get_current_timestamp()
            )
            
            # Step 2: Transform data
            task_logger.info("Step 2: Transforming data")
            transformed_data = self.transform_data(enriched_model)
            
            # Step 3: Send to external API
            task_logger.info("Step 3: Sending to external API")
            external_result = await self.http_client.send_to_external_api(transformed_data)
            
            # Step 4: Send callback if URL provided
            callback_sent = False
            if request_data.callback_url:
                task_logger.info("Step 4: Sending callback")
                callback_payload = CallbackPayload(
                    job_id=job_id,
                    status="completed",
                    result={
                        'transformed_data': transformed_data,
                        'external_api_response': external_result
                    }
                )
                
                callback_sent = await self.http_client.send_callback(
                    request_data.callback_url,
                    callback_payload.model_dump()
                )
            
            # Create final result
            completed_at = get_current_timestamp()
            result = ProcessingResult(
                job_id=job_id,
                status="completed",
                result={
                    'enriched_data': enriched_data,
                    'transformed_data': transformed_data,
                    'external_api_response': external_result,
                    'callback_sent': callback_sent
                },
                started_at=started_at,
                completed_at=completed_at
            )
            
            # Save result to storage
            self.storage.save_processing_result(job_id, result)
            
            task_logger.info(
                "Background processing completed successfully",
                processing_time_ms=self._calculate_processing_time(started_at, completed_at)
            )
            
            return result
            
        except Exception as e:
            task_logger.error(
                "Background processing failed",
                error=str(e),
                processing_time_ms=self._calculate_processing_time(started_at)
            )
            
            # Create error result
            error_result = ProcessingResult(
                job_id=job_id,
                status="failed",
                error=str(e),
                started_at=started_at,
                completed_at=get_current_timestamp()
            )
            
            # Try to save error result
            try:
                self.storage.save_processing_result(job_id, error_result)
            except Exception as save_error:
                task_logger.error("Failed to save error result", error=str(save_error))
            
            # Try to send error callback if URL provided
            if request_data.callback_url:
                try:
                    error_callback = CallbackPayload(
                        job_id=job_id,
                        status="failed",
                        error=str(e)
                    )
                    
                    await self.http_client.send_callback(
                        request_data.callback_url,
                        error_callback.model_dump()
                    )
                except Exception as callback_error:
                    task_logger.error(
                        "Failed to send error callback",
                        callback_error=str(callback_error)
                    )
            
            return error_result
    
    async def process_direct_task(
        self,
        job_id: str,
        task_type: str,
        data: Dict[str, Any],
        callback_url: Optional[str] = None,
        correlation_id: Optional[str] = None
    ) -> ProcessingResult:
        """
        Process direct task execution (bypassing webhook validation).
        
        Args:
            job_id: Unique job identifier
            task_type: Type of task to execute
            data: Task data
            callback_url: Optional callback URL
            correlation_id: Optional correlation ID for tracing
            
        Returns:
            ProcessingResult: Processing result
        """
        task_logger = setup_logging(correlation_id=correlation_id, job_id=job_id)
        started_at = get_current_timestamp()
        
        try:
            task_logger.info(
                "Starting direct task processing",
                task_type=task_type
            )
            
            # Convert to webhook request format for consistent processing
            webhook_request = WebhookRequest(
                event_type=task_type,
                payload=data,
                callback_url=callback_url
            )
            
            # Use the same processing pipeline
            return await self.process_webhook_data(job_id, webhook_request, correlation_id)
            
        except Exception as e:
            task_logger.error(
                "Direct task processing failed",
                error=str(e),
                task_type=task_type
            )
            
            error_result = ProcessingResult(
                job_id=job_id,
                status="failed",
                error=str(e),
                started_at=started_at,
                completed_at=get_current_timestamp()
            )
            
            return error_result
    
    def _calculate_processing_time(
        self, 
        start_time: str, 
        end_time: Optional[str] = None
    ) -> int:
        """
        Calculate processing time in milliseconds.
        
        Args:
            start_time: Start timestamp (ISO format)
            end_time: End timestamp (ISO format), uses current time if None
            
        Returns:
            int: Processing time in milliseconds
        """
        try:
            start_dt = datetime.fromisoformat(start_time.replace('Z', '+00:00'))
            
            if end_time:
                end_dt = datetime.fromisoformat(end_time.replace('Z', '+00:00'))
            else:
                end_dt = datetime.now(timezone.utc)
            
            delta = end_dt - start_dt
            return int(delta.total_seconds() * 1000)
            
        except Exception:
            return 0


# Global data processor instance
data_processor = DataProcessor()
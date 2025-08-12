"""HTTP client utilities with retry logic."""

import os
import structlog
from typing import Any, Dict, Optional, Union
import httpx
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    before_sleep_log
)

from .utils import get_current_timestamp


logger = structlog.get_logger()


class HTTPClient:
    """Async HTTP client with retry logic and timeout configuration."""
    
    def __init__(self):
        self.timeout = httpx.Timeout(
            connect=int(os.getenv('HTTP_CONNECT_TIMEOUT', '10')),
            read=int(os.getenv('HTTP_READ_TIMEOUT', '30')),
            write=int(os.getenv('HTTP_WRITE_TIMEOUT', '30')),
            pool=int(os.getenv('HTTP_POOL_TIMEOUT', '10'))
        )
        
        self.retry_attempts = int(os.getenv('RETRY_ATTEMPTS', '5'))
        self.retry_backoff_factor = int(os.getenv('RETRY_BACKOFF_FACTOR', '2'))
        
        # External API configuration
        self.external_api_key = os.getenv('EXTERNAL_API_KEY')
        self.external_api_base_url = os.getenv('EXTERNAL_API_BASE_URL', 'https://jsonplaceholder.typicode.com')
    
    async def _make_request(
        self,
        method: str,
        url: str,
        headers: Optional[Dict[str, str]] = None,
        json_data: Optional[Dict[str, Any]] = None,
        params: Optional[Dict[str, Any]] = None
    ) -> httpx.Response:
        """
        Make HTTP request with retry logic.
        
        Args:
            method: HTTP method (GET, POST, etc.)
            url: Request URL
            headers: Optional headers
            json_data: Optional JSON data for request body
            params: Optional query parameters
            
        Returns:
            httpx.Response: Response object
            
        Raises:
            httpx.HTTPError: For HTTP errors
            httpx.RequestError: For request errors
        """
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            
            @retry(
                stop=stop_after_attempt(self.retry_attempts),
                wait=wait_exponential(
                    multiplier=1, 
                    min=1, 
                    max=60,
                    exp_base=self.retry_backoff_factor
                ),
                retry=retry_if_exception_type((
                    httpx.RequestError,
                    httpx.HTTPStatusError
                )),
                before_sleep=before_sleep_log(logger, structlog.INFO),
                reraise=True
            )
            async def _request():
                return await client.request(
                    method=method,
                    url=url,
                    headers=headers,
                    json=json_data,
                    params=params
                )
            
            return await _request()
    
    async def enrich_data(self, original_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Enrich original data by calling external API.
        
        This is a mock implementation that calls JSONPlaceholder API.
        In a real scenario, you would integrate with your actual enrichment service.
        
        Args:
            original_data: Original event data
            
        Returns:
            dict: Enriched data
        """
        try:
            # Mock enrichment - get user data if user_id is present
            user_id = original_data.get('payload', {}).get('user_id', 1)
            
            headers = {}
            if self.external_api_key:
                headers['Authorization'] = f'Bearer {self.external_api_key}'
            
            # Call external API for enrichment
            response = await self._make_request(
                method='GET',
                url=f'{self.external_api_base_url}/users/{user_id}',
                headers=headers
            )
            
            response.raise_for_status()
            user_data = response.json()
            
            enriched_data = {
                'user_profile': user_data,
                'enrichment_timestamp': get_current_timestamp(),
                'enrichment_source': 'external_api'
            }
            
            logger.info(
                "Data enrichment successful",
                user_id=user_id,
                enriched_keys=list(enriched_data.keys())
            )
            
            return enriched_data
            
        except Exception as e:
            logger.error(
                "Failed to enrich data",
                error=str(e),
                original_data_keys=list(original_data.keys())
            )
            # Return minimal enrichment on failure
            return {
                'enrichment_status': 'failed',
                'enrichment_error': str(e),
                'enrichment_timestamp': get_current_timestamp()
            }
    
    async def send_to_external_api(
        self, 
        transformed_data: Dict[str, Any],
        endpoint_url: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Send transformed data to external API.
        
        Args:
            transformed_data: Data to send
            endpoint_url: Optional specific endpoint URL
            
        Returns:
            dict: API response data
        """
        try:
            # Use provided endpoint or default
            url = endpoint_url or f'{self.external_api_base_url}/posts'
            
            headers = {'Content-Type': 'application/json'}
            if self.external_api_key:
                headers['Authorization'] = f'Bearer {self.external_api_key}'
            
            response = await self._make_request(
                method='POST',
                url=url,
                headers=headers,
                json_data=transformed_data
            )
            
            response.raise_for_status()
            result = response.json()
            
            logger.info(
                "Successfully sent data to external API",
                url=url,
                status_code=response.status_code
            )
            
            return {
                'status': 'success',
                'response': result,
                'sent_at': get_current_timestamp()
            }
            
        except Exception as e:
            logger.error(
                "Failed to send data to external API",
                error=str(e),
                url=url if 'url' in locals() else 'unknown'
            )
            raise
    
    async def send_callback(
        self,
        callback_url: str,
        payload: Dict[str, Any]
    ) -> bool:
        """
        Send callback to specified URL.
        
        Args:
            callback_url: URL to send callback to
            payload: Callback payload
            
        Returns:
            bool: Success status
        """
        try:
            headers = {'Content-Type': 'application/json'}
            
            response = await self._make_request(
                method='POST',
                url=callback_url,
                headers=headers,
                json_data=payload
            )
            
            response.raise_for_status()
            
            logger.info(
                "Callback sent successfully",
                callback_url=callback_url,
                status_code=response.status_code
            )
            
            return True
            
        except Exception as e:
            logger.error(
                "Failed to send callback",
                error=str(e),
                callback_url=callback_url
            )
            return False


# Global HTTP client instance
http_client = HTTPClient()
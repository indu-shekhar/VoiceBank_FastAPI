"""
Banking Service - RabbitMQ Message Queue Client
"""
import asyncio
import json
import uuid
import base64
from typing import Optional, Dict, Any, Callable
from collections import defaultdict

import aio_pika
from aio_pika import Message, DeliveryMode
from loguru import logger

from app.config import get_settings

settings = get_settings()


class BiometricMQClient:
    """RabbitMQ client for communicating with biometric services"""
    
    def __init__(self):
        self.connection: Optional[aio_pika.Connection] = None
        self.channel: Optional[aio_pika.Channel] = None
        self.exchange: Optional[aio_pika.Exchange] = None
        self.pending_requests: Dict[str, asyncio.Future] = {}
        self._result_consumers_started = False
    
    async def connect(self):
        """Establish connection to RabbitMQ"""
        connection_url = (
            f"amqp://{settings.RABBITMQ_USER}:{settings.RABBITMQ_PASSWORD}"
            f"@{settings.RABBITMQ_HOST}:{settings.RABBITMQ_PORT}{settings.RABBITMQ_VHOST}"
        )
        
        self.connection = await aio_pika.connect_robust(connection_url)
        self.channel = await self.connection.channel()
        
        # Declare exchange
        self.exchange = await self.channel.declare_exchange(
            settings.EXCHANGE_BIOMETRIC,
            aio_pika.ExchangeType.DIRECT,
            durable=True
        )
        
        # Start consuming result queues
        await self._setup_result_consumers()
        
        logger.info("Connected to RabbitMQ")
    
    async def _setup_result_consumers(self):
        """Set up consumers for result queues"""
        if self._result_consumers_started:
            return
        
        # Voice result queue
        voice_result_queue = await self.channel.declare_queue(
            settings.QUEUE_VOICE_RESULT,
            durable=True
        )
        await voice_result_queue.bind(self.exchange, routing_key=settings.QUEUE_VOICE_RESULT)
        await voice_result_queue.consume(self._handle_result)
        
        # Face result queue
        face_result_queue = await self.channel.declare_queue(
            settings.QUEUE_FACE_RESULT,
            durable=True
        )
        await face_result_queue.bind(self.exchange, routing_key=settings.QUEUE_FACE_RESULT)
        await face_result_queue.consume(self._handle_result)
        
        self._result_consumers_started = True
        logger.info("Result queue consumers started")
    
    async def _handle_result(self, message: aio_pika.IncomingMessage):
        """Handle result messages from biometric services"""
        async with message.process():
            try:
                data = json.loads(message.body)
                correlation_id = data.get("correlation_id")
                
                if correlation_id in self.pending_requests:
                    future = self.pending_requests.pop(correlation_id)
                    if not future.done():
                        future.set_result(data)
                else:
                    logger.warning(f"Received result for unknown correlation_id: {correlation_id}")
                    
            except Exception as e:
                logger.error(f"Failed to handle result: {e}")
    
    async def _publish_and_wait(
        self,
        routing_key: str,
        data: dict,
        timeout: float = 30.0
    ) -> dict:
        """
        Publish message and wait for result
        
        Args:
            routing_key: Queue to publish to
            data: Message data
            timeout: Timeout in seconds
            
        Returns:
            Result dict from biometric service
        """
        correlation_id = str(uuid.uuid4())
        data["correlation_id"] = correlation_id
        
        # Create future for response
        future = asyncio.get_event_loop().create_future()
        self.pending_requests[correlation_id] = future
        
        # Publish message
        message = Message(
            body=json.dumps(data).encode(),
            delivery_mode=DeliveryMode.PERSISTENT,
            content_type="application/json"
        )
        
        await self.exchange.publish(message, routing_key=routing_key)
        
        try:
            # Wait for result
            result = await asyncio.wait_for(future, timeout=timeout)
            return result
        except asyncio.TimeoutError:
            self.pending_requests.pop(correlation_id, None)
            raise TimeoutError(f"Biometric operation timed out after {timeout}s")
    
    async def extract_voice_embedding(self, audio_bytes: bytes) -> dict:
        """
        Request voice embedding extraction
        
        Args:
            audio_bytes: Raw audio file bytes
            
        Returns:
            Dict with embedding data or error
        """
        data = {
            "audio_data": base64.b64encode(audio_bytes).decode()
        }
        
        return await self._publish_and_wait(
            settings.QUEUE_VOICE_EXTRACT,
            data,
            timeout=60.0  # Voice processing can take time
        )
    
    async def verify_voice(
        self,
        stored_embedding: str,
        stored_shape: list,
        test_audio_bytes: bytes = None,
        test_embedding: str = None,
        test_shape: list = None,
        threshold: float = None
    ) -> dict:
        """
        Request voice verification
        
        Args:
            stored_embedding: Base64 encoded stored embedding
            stored_shape: Shape of stored embedding
            test_audio_bytes: Raw audio to verify (optional if test_embedding provided)
            test_embedding: Base64 encoded test embedding (optional if test_audio provided)
            test_shape: Shape of test embedding
            threshold: Verification threshold
            
        Returns:
            Dict with verification result
        """
        data = {
            "embedding1_data": stored_embedding,
            "embedding1_shape": stored_shape
        }
        
        if test_audio_bytes:
            data["audio2_data"] = base64.b64encode(test_audio_bytes).decode()
        elif test_embedding:
            data["embedding2_data"] = test_embedding
            data["embedding2_shape"] = test_shape or [1, 192]
        
        if threshold:
            data["threshold"] = threshold
        
        return await self._publish_and_wait(
            settings.QUEUE_VOICE_VERIFY,
            data,
            timeout=60.0
        )
    
    async def extract_face_embedding(self, image_bytes: bytes) -> dict:
        """
        Request face embedding extraction
        
        Args:
            image_bytes: Raw image file bytes
            
        Returns:
            Dict with embedding data or error
        """
        data = {
            "image_data": base64.b64encode(image_bytes).decode()
        }
        
        return await self._publish_and_wait(
            settings.QUEUE_FACE_EXTRACT,
            data,
            timeout=30.0
        )
    
    async def verify_face(
        self,
        stored_embedding: str,
        stored_shape: list,
        test_image_bytes: bytes = None,
        test_embedding: str = None,
        test_shape: list = None,
        tolerance: float = None
    ) -> dict:
        """
        Request face verification
        
        Args:
            stored_embedding: Base64 encoded stored embedding
            stored_shape: Shape of stored embedding
            test_image_bytes: Raw image to verify (optional if test_embedding provided)
            test_embedding: Base64 encoded test embedding (optional if test_image provided)
            test_shape: Shape of test embedding
            tolerance: Verification tolerance
            
        Returns:
            Dict with verification result
        """
        data = {
            "embedding1_data": stored_embedding,
            "embedding1_shape": stored_shape
        }
        
        if test_image_bytes:
            data["image2_data"] = base64.b64encode(test_image_bytes).decode()
        elif test_embedding:
            data["embedding2_data"] = test_embedding
            data["embedding2_shape"] = test_shape or [128]
        
        if tolerance:
            data["tolerance"] = tolerance
        
        return await self._publish_and_wait(
            settings.QUEUE_FACE_VERIFY,
            data,
            timeout=30.0
        )
    
    async def close(self):
        """Close connection"""
        if self.connection:
            await self.connection.close()
            logger.info("Disconnected from RabbitMQ")


# Global client instance
mq_client = BiometricMQClient()


async def get_mq_client() -> BiometricMQClient:
    """Get MQ client instance"""
    return mq_client

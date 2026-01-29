"""
Voice Authentication Service - RabbitMQ Consumer
"""
import asyncio
import json
import base64
from typing import Optional

import aio_pika
from aio_pika import Message, DeliveryMode
from loguru import logger

from app.config import get_settings
from app.voice_processor import (
    extract_embedding_from_bytes,
    verify_voice,
    cleanup_temp_file
)

settings = get_settings()


class VoiceAuthConsumer:
    """RabbitMQ consumer for voice authentication tasks"""
    
    def __init__(self):
        self.connection: Optional[aio_pika.Connection] = None
        self.channel: Optional[aio_pika.Channel] = None
        self.exchange: Optional[aio_pika.Exchange] = None
    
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
        
        # Declare and bind queues
        await self._setup_queues()
        
        logger.info("Connected to RabbitMQ")
    
    async def _setup_queues(self):
        """Set up queues and bindings"""
        # Voice extract queue
        extract_queue = await self.channel.declare_queue(
            settings.QUEUE_VOICE_EXTRACT,
            durable=True
        )
        await extract_queue.bind(self.exchange, routing_key=settings.QUEUE_VOICE_EXTRACT)
        
        # Voice verify queue
        verify_queue = await self.channel.declare_queue(
            settings.QUEUE_VOICE_VERIFY,
            durable=True
        )
        await verify_queue.bind(self.exchange, routing_key=settings.QUEUE_VOICE_VERIFY)
        
        # Result queue
        result_queue = await self.channel.declare_queue(
            settings.QUEUE_VOICE_RESULT,
            durable=True
        )
        await result_queue.bind(self.exchange, routing_key=settings.QUEUE_VOICE_RESULT)
        
        # Set up consumers
        await extract_queue.consume(self._handle_extract)
        await verify_queue.consume(self._handle_verify)
        
        logger.info("Voice auth queues configured")
    
    async def _handle_extract(self, message: aio_pika.IncomingMessage):
        """Handle embedding extraction request"""
        async with message.process():
            try:
                data = json.loads(message.body)
                correlation_id = data.get("correlation_id")
                audio_base64 = data.get("audio_data")
                
                logger.info(f"Processing extract request: {correlation_id}")
                
                # Decode audio
                audio_bytes = base64.b64decode(audio_base64)
                
                # Extract embedding
                embedding, temp_path = extract_embedding_from_bytes(audio_bytes)
                
                # Cleanup
                cleanup_temp_file(temp_path)
                
                # Prepare response
                response = {
                    "correlation_id": correlation_id,
                    "success": True,
                    "operation": "extract",
                    "embedding": base64.b64encode(embedding.tobytes()).decode(),
                    "embedding_shape": list(embedding.shape),
                    "embedding_version": settings.EMBEDDING_VERSION
                }
                
                await self._publish_result(response)
                
            except Exception as e:
                logger.error(f"Extract failed: {e}")
                response = {
                    "correlation_id": data.get("correlation_id"),
                    "success": False,
                    "operation": "extract",
                    "error": str(e)
                }
                await self._publish_result(response)
    
    async def _handle_verify(self, message: aio_pika.IncomingMessage):
        """Handle voice verification request"""
        async with message.process():
            try:
                data = json.loads(message.body)
                correlation_id = data.get("correlation_id")
                
                logger.info(f"Processing verify request: {correlation_id}")
                
                # Get embeddings - can be base64 encoded or from audio
                import numpy as np
                
                embedding1 = None
                embedding2 = None
                temp_paths = []
                
                # Handle embedding1 (stored embedding)
                if "embedding1_data" in data:
                    emb_bytes = base64.b64decode(data["embedding1_data"])
                    embedding1 = np.frombuffer(emb_bytes, dtype=np.float32).reshape(
                        data.get("embedding1_shape", (1, 192))
                    )
                elif "audio1_data" in data:
                    audio_bytes = base64.b64decode(data["audio1_data"])
                    embedding1, path = extract_embedding_from_bytes(audio_bytes)
                    temp_paths.append(path)
                
                # Handle embedding2 (test embedding)
                if "embedding2_data" in data:
                    emb_bytes = base64.b64decode(data["embedding2_data"])
                    embedding2 = np.frombuffer(emb_bytes, dtype=np.float32).reshape(
                        data.get("embedding2_shape", (1, 192))
                    )
                elif "audio2_data" in data:
                    audio_bytes = base64.b64decode(data["audio2_data"])
                    embedding2, path = extract_embedding_from_bytes(audio_bytes)
                    temp_paths.append(path)
                
                # Get threshold
                threshold = data.get("threshold", settings.VOICE_VERIFY_THRESHOLD)
                
                # Verify
                is_match, distance = verify_voice(embedding1, embedding2, threshold)
                
                # Cleanup
                for path in temp_paths:
                    cleanup_temp_file(path)
                
                # Response
                response = {
                    "correlation_id": correlation_id,
                    "success": True,
                    "operation": "verify",
                    "is_match": is_match,
                    "distance": distance,
                    "threshold": threshold
                }
                
                await self._publish_result(response)
                
            except Exception as e:
                logger.error(f"Verify failed: {e}")
                response = {
                    "correlation_id": data.get("correlation_id"),
                    "success": False,
                    "operation": "verify",
                    "error": str(e)
                }
                await self._publish_result(response)
    
    async def _publish_result(self, result: dict):
        """Publish result to result queue"""
        message = Message(
            body=json.dumps(result).encode(),
            delivery_mode=DeliveryMode.PERSISTENT,
            content_type="application/json"
        )
        
        await self.exchange.publish(
            message,
            routing_key=settings.QUEUE_VOICE_RESULT
        )
    
    async def close(self):
        """Close connection"""
        if self.connection:
            await self.connection.close()
            logger.info("Disconnected from RabbitMQ")


# Global consumer instance
consumer = VoiceAuthConsumer()


async def start_consumer():
    """Start the RabbitMQ consumer"""
    await consumer.connect()
    logger.info("Voice auth consumer started")


async def stop_consumer():
    """Stop the RabbitMQ consumer"""
    await consumer.close()

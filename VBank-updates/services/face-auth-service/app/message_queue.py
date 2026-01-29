"""
Face Authentication Service - RabbitMQ Consumer
"""
import asyncio
import json
import base64
from typing import Optional

import aio_pika
from aio_pika import Message, DeliveryMode
from loguru import logger
import numpy as np

from app.config import get_settings
from app.face_processor import (
    extract_face_encoding_from_bytes,
    verify_face,
    cleanup_temp_file
)

settings = get_settings()


class FaceAuthConsumer:
    """RabbitMQ consumer for face authentication tasks"""
    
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
        # Face extract queue
        extract_queue = await self.channel.declare_queue(
            settings.QUEUE_FACE_EXTRACT,
            durable=True
        )
        await extract_queue.bind(self.exchange, routing_key=settings.QUEUE_FACE_EXTRACT)
        
        # Face verify queue
        verify_queue = await self.channel.declare_queue(
            settings.QUEUE_FACE_VERIFY,
            durable=True
        )
        await verify_queue.bind(self.exchange, routing_key=settings.QUEUE_FACE_VERIFY)
        
        # Result queue
        result_queue = await self.channel.declare_queue(
            settings.QUEUE_FACE_RESULT,
            durable=True
        )
        await result_queue.bind(self.exchange, routing_key=settings.QUEUE_FACE_RESULT)
        
        # Set up consumers
        await extract_queue.consume(self._handle_extract)
        await verify_queue.consume(self._handle_verify)
        
        logger.info("Face auth queues configured")
    
    async def _handle_extract(self, message: aio_pika.IncomingMessage):
        """Handle face encoding extraction request"""
        async with message.process():
            try:
                data = json.loads(message.body)
                correlation_id = data.get("correlation_id")
                image_base64 = data.get("image_data")
                
                logger.info(f"Processing face extract request: {correlation_id}")
                
                # Decode image
                image_bytes = base64.b64decode(image_base64)
                
                # Extract encoding
                encoding, temp_path = extract_face_encoding_from_bytes(image_bytes)
                
                # Cleanup
                cleanup_temp_file(temp_path)
                
                if encoding is None:
                    response = {
                        "correlation_id": correlation_id,
                        "success": False,
                        "operation": "extract",
                        "error": "No face detected in image"
                    }
                else:
                    response = {
                        "correlation_id": correlation_id,
                        "success": True,
                        "operation": "extract",
                        "embedding": base64.b64encode(encoding.astype(np.float64).tobytes()).decode(),
                        "embedding_shape": list(encoding.shape),
                        "embedding_version": settings.EMBEDDING_VERSION
                    }
                
                await self._publish_result(response)
                
            except Exception as e:
                logger.error(f"Face extract failed: {e}")
                response = {
                    "correlation_id": data.get("correlation_id"),
                    "success": False,
                    "operation": "extract",
                    "error": str(e)
                }
                await self._publish_result(response)
    
    async def _handle_verify(self, message: aio_pika.IncomingMessage):
        """Handle face verification request"""
        async with message.process():
            try:
                data = json.loads(message.body)
                correlation_id = data.get("correlation_id")
                
                logger.info(f"Processing face verify request: {correlation_id}")
                
                encoding1 = None
                encoding2 = None
                temp_paths = []
                
                # Handle encoding1 (stored encoding)
                if "embedding1_data" in data:
                    emb_bytes = base64.b64decode(data["embedding1_data"])
                    encoding1 = np.frombuffer(emb_bytes, dtype=np.float64).reshape(
                        data.get("embedding1_shape", (128,))
                    )
                elif "image1_data" in data:
                    image_bytes = base64.b64decode(data["image1_data"])
                    encoding1, path = extract_face_encoding_from_bytes(image_bytes)
                    temp_paths.append(path)
                
                # Handle encoding2 (test encoding)
                if "embedding2_data" in data:
                    emb_bytes = base64.b64decode(data["embedding2_data"])
                    encoding2 = np.frombuffer(emb_bytes, dtype=np.float64).reshape(
                        data.get("embedding2_shape", (128,))
                    )
                elif "image2_data" in data:
                    image_bytes = base64.b64decode(data["image2_data"])
                    encoding2, path = extract_face_encoding_from_bytes(image_bytes)
                    temp_paths.append(path)
                
                # Get tolerance
                tolerance = data.get("tolerance", settings.FACE_TOLERANCE)
                
                # Check for None encodings
                if encoding1 is None or encoding2 is None:
                    response = {
                        "correlation_id": correlation_id,
                        "success": False,
                        "operation": "verify",
                        "error": "Could not extract face from one or both images"
                    }
                else:
                    # Verify
                    is_match, distance = verify_face(encoding1, encoding2, tolerance)
                    
                    response = {
                        "correlation_id": correlation_id,
                        "success": True,
                        "operation": "verify",
                        "is_match": is_match,
                        "distance": distance,
                        "tolerance": tolerance
                    }
                
                # Cleanup
                for path in temp_paths:
                    cleanup_temp_file(path)
                
                await self._publish_result(response)
                
            except Exception as e:
                logger.error(f"Face verify failed: {e}")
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
            routing_key=settings.QUEUE_FACE_RESULT
        )
    
    async def close(self):
        """Close connection"""
        if self.connection:
            await self.connection.close()
            logger.info("Disconnected from RabbitMQ")


# Global consumer instance
consumer = FaceAuthConsumer()


async def start_consumer():
    """Start the RabbitMQ consumer"""
    await consumer.connect()
    logger.info("Face auth consumer started")


async def stop_consumer():
    """Stop the RabbitMQ consumer"""
    await consumer.close()

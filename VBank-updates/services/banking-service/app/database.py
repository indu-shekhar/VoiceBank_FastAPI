"""
Banking Service - MongoDB Database Connection and Collections
"""
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import IndexModel, ASCENDING
from loguru import logger

from app.config import get_settings

settings = get_settings()

# Global database client
_client: AsyncIOMotorClient = None
_db: AsyncIOMotorDatabase = None


async def connect_to_mongodb():
    """Connect to MongoDB"""
    global _client, _db
    
    logger.info(f"Connecting to MongoDB at {settings.MONGODB_URL}...")
    
    _client = AsyncIOMotorClient(settings.MONGODB_URL)
    _db = _client[settings.MONGODB_DATABASE]
    
    # Create indexes
    await create_indexes()
    
    logger.info(f"Connected to MongoDB database: {settings.MONGODB_DATABASE}")


async def create_indexes():
    """Create necessary indexes for collections"""
    # Users collection indexes
    users_collection = _db["users"]
    await users_collection.create_indexes([
        IndexModel([("email", ASCENDING)], unique=True),
        IndexModel([("user_id", ASCENDING)], unique=True)
    ])
    
    # Transactions collection indexes
    transactions_collection = _db["transactions"]
    await transactions_collection.create_indexes([
        IndexModel([("acc_email", ASCENDING)]),
        IndexModel([("timestamp", ASCENDING)])
    ])
    
    logger.info("MongoDB indexes created")


async def close_mongodb_connection():
    """Close MongoDB connection"""
    global _client
    
    if _client:
        _client.close()
        logger.info("MongoDB connection closed")


def get_database() -> AsyncIOMotorDatabase:
    """Get database instance"""
    return _db


def get_users_collection():
    """Get users collection"""
    return _db["users"]


def get_transactions_collection():
    """Get transactions collection"""
    return _db["transactions"]

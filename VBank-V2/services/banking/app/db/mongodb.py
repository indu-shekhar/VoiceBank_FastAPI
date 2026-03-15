"""
Banking Service — MongoDB connection & collection accessors.
"""
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import IndexModel, ASCENDING
from loguru import logger

from app.config import get_settings

settings = get_settings()

_client: AsyncIOMotorClient = None
_db: AsyncIOMotorDatabase = None


async def connect_to_mongodb():
    global _client, _db
    logger.info(f"Connecting to MongoDB …")
    _client = AsyncIOMotorClient(settings.MONGODB_URL)
    _db = _client[settings.MONGODB_DATABASE]
    await _create_indexes()
    logger.info(f"MongoDB connected — db={settings.MONGODB_DATABASE}")


async def _create_indexes():
    users = _db["users"]
    await users.create_indexes([
        IndexModel([("email", ASCENDING)], unique=True),
        IndexModel([("user_id", ASCENDING)], unique=True),
    ])
    txns = _db["transactions"]
    await txns.create_indexes([
        IndexModel([("acc_email", ASCENDING)]),
        IndexModel([("timestamp", ASCENDING)]),
    ])
    logger.info("MongoDB indexes ensured")


async def close_mongodb_connection():
    global _client
    if _client:
        _client.close()
        logger.info("MongoDB disconnected")


def get_database() -> AsyncIOMotorDatabase:
    return _db


def get_users_collection():
    return _db["users"]


def get_transactions_collection():
    return _db["transactions"]

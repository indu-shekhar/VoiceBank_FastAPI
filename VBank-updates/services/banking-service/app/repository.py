"""
Banking Service - User and Transaction Repository
"""
from datetime import datetime
from typing import Optional, List
from bson import ObjectId
from loguru import logger

from app.database import get_users_collection, get_transactions_collection
from app.redis_client import cache_user_profile, get_cached_user_profile, invalidate_user_cache
from app.config import get_settings

settings = get_settings()


# User Repository Functions

async def create_user(
    email: str,
    user_id: str,
    voice_embedding: str,
    voice_embedding_shape: list,
    voice_embedding_version: str,
    face_embedding: str,
    face_embedding_shape: list,
    face_embedding_version: str,
    balance: float = None
) -> dict:
    """
    Create new user in MongoDB
    
    Returns:
        Created user document
    """
    users = get_users_collection()
    
    balance = balance or settings.DEFAULT_BALANCE
    now = datetime.utcnow()
    
    user_doc = {
        "email": email,
        "user_id": user_id,
        "balance": balance,
        "voice_embedding": voice_embedding,
        "voice_embedding_shape": voice_embedding_shape,
        "voice_embedding_version": voice_embedding_version,
        "face_embedding": face_embedding,
        "face_embedding_shape": face_embedding_shape,
        "face_embedding_version": face_embedding_version,
        "created_at": now,
        "updated_at": now
    }
    
    result = await users.insert_one(user_doc)
    user_doc["_id"] = result.inserted_id
    
    logger.info(f"User created: {email}")
    
    return user_doc


async def get_user_by_email(email: str, use_cache: bool = True) -> Optional[dict]:
    """
    Get user by email, with optional Redis caching
    """
    # Try cache first
    if use_cache:
        cached = await get_cached_user_profile(email)
        if cached:
            logger.debug(f"User cache hit: {email}")
            return cached
    
    users = get_users_collection()
    user = await users.find_one({"email": email})
    
    if user:
        user["_id"] = str(user["_id"])
        
        # Cache for future requests
        if use_cache:
            await cache_user_profile(email, user)
    
    return user


async def get_user_by_user_id(user_id: str) -> Optional[dict]:
    """
    Get user by user_id (for transfers) - case-insensitive search
    """
    users = get_users_collection()
    # Case-insensitive regex search
    user = await users.find_one({
        "user_id": {"$regex": f"^{user_id}$", "$options": "i"}
    })
    
    if user:
        user["_id"] = str(user["_id"])
    
    return user


async def get_user_by_identifier(identifier: str) -> Optional[dict]:
    """
    Get user by user_id OR email (case-insensitive)
    
    This allows transfers to be initiated using either:
    - user_id (e.g., "john_doe")
    - email (e.g., "john@example.com")
    
    Args:
        identifier: User ID or email address
        
    Returns:
        User document if found, None otherwise
    """
    users = get_users_collection()
    
    # Case-insensitive search on both user_id and email
    user = await users.find_one({
        "$or": [
            {"user_id": {"$regex": f"^{identifier}$", "$options": "i"}},
            {"email": {"$regex": f"^{identifier}$", "$options": "i"}}
        ]
    })
    
    if user:
        user["_id"] = str(user["_id"])
        logger.debug(f"Found user by identifier '{identifier}': {user['email']}")
    else:
        logger.debug(f"No user found for identifier: {identifier}")
    
    return user


async def user_exists(email: str) -> bool:
    """
    Check if user with email exists
    """
    users = get_users_collection()
    count = await users.count_documents({"email": email})
    return count > 0


async def update_user_balance(email: str, new_balance: float) -> bool:
    """
    Update user's balance
    """
    users = get_users_collection()
    
    result = await users.update_one(
        {"email": email},
        {
            "$set": {
                "balance": new_balance,
                "updated_at": datetime.utcnow()
            }
        }
    )
    
    if result.modified_count > 0:
        # Invalidate cache
        await invalidate_user_cache(email)
        return True
    
    return False


async def update_user_embeddings(
    email: str,
    voice_embedding: str = None,
    voice_embedding_shape: list = None,
    voice_embedding_version: str = None,
    face_embedding: str = None,
    face_embedding_shape: list = None,
    face_embedding_version: str = None
) -> bool:
    """
    Update user's biometric embeddings
    """
    users = get_users_collection()
    
    update_doc = {"updated_at": datetime.utcnow()}
    
    if voice_embedding:
        update_doc["voice_embedding"] = voice_embedding
        update_doc["voice_embedding_shape"] = voice_embedding_shape
        update_doc["voice_embedding_version"] = voice_embedding_version
    
    if face_embedding:
        update_doc["face_embedding"] = face_embedding
        update_doc["face_embedding_shape"] = face_embedding_shape
        update_doc["face_embedding_version"] = face_embedding_version
    
    result = await users.update_one(
        {"email": email},
        {"$set": update_doc}
    )
    
    if result.modified_count > 0:
        await invalidate_user_cache(email)
        return True
    
    return False


# Transaction Repository Functions

async def create_transaction(
    acc_email: str,
    transaction_type: str,
    amount: float,
    sent_to_email: str = None
) -> dict:
    """
    Create transaction record
    """
    transactions = get_transactions_collection()
    
    tx_doc = {
        "acc_email": acc_email,
        "sent_to_email": sent_to_email,
        "transaction_type": transaction_type,
        "amount": amount,
        "timestamp": datetime.utcnow()
    }
    
    result = await transactions.insert_one(tx_doc)
    tx_doc["_id"] = str(result.inserted_id)
    tx_doc["transaction_id"] = str(result.inserted_id)
    
    logger.info(f"Transaction created: {transaction_type} {amount} for {acc_email}")
    
    return tx_doc


async def get_user_transactions(
    email: str,
    limit: int = 10,
    skip: int = 0
) -> List[dict]:
    """
    Get user's transaction history
    """
    transactions = get_transactions_collection()
    
    cursor = transactions.find({"acc_email": email}).sort("timestamp", -1).skip(skip).limit(limit)
    
    result = []
    async for tx in cursor:
        tx["_id"] = str(tx["_id"])
        tx["transaction_id"] = str(tx["_id"])
        result.append(tx)
    
    return result


async def get_transaction_count(email: str) -> int:
    """
    Get total transaction count for user
    """
    transactions = get_transactions_collection()
    return await transactions.count_documents({"acc_email": email})


# Transfer Logic

async def transfer_money(
    from_email: str,
    to_user_id: str,
    amount: float
) -> dict:
    """
    Transfer money between users
    
    Args:
        from_email: Sender's email
        to_user_id: Recipient's user_id OR email (case-insensitive)
        amount: Amount to transfer
    
    Returns:
        Dict with success status, message, and new balance
    """
    # Get sender
    sender = await get_user_by_email(from_email)
    if not sender:
        return {"success": False, "error": "Sender not found"}
    
    # Check balance
    if sender["balance"] < amount:
        return {"success": False, "error": "Insufficient balance"}
    
    # Get recipient using case-insensitive search on both user_id and email
    recipient = await get_user_by_identifier(to_user_id)
    if not recipient:
        return {"success": False, "error": f"Recipient '{to_user_id}' not found"}
    
    if recipient["email"] == from_email:
        return {"success": False, "error": "Cannot transfer to yourself"}
    
    # Update balances
    new_sender_balance = sender["balance"] - amount
    new_recipient_balance = recipient["balance"] + amount
    
    await update_user_balance(from_email, new_sender_balance)
    await update_user_balance(recipient["email"], new_recipient_balance)
    
    # Create transaction records
    debit_tx = await create_transaction(
        acc_email=from_email,
        transaction_type="Debit",
        amount=amount,
        sent_to_email=recipient["email"]
    )
    
    await create_transaction(
        acc_email=recipient["email"],
        transaction_type="Credit",
        amount=amount,
        sent_to_email=from_email
    )
    
    logger.info(f"Transfer completed: {from_email} -> {to_user_id}, amount: {amount}")
    
    return {
        "success": True,
        "message": f"Successfully transferred ${amount:.2f} to {to_user_id}",
        "new_balance": new_sender_balance,
        "transaction_id": debit_tx["transaction_id"]
    }

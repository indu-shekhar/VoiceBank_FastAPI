"""
Banking Service — User & Transaction repository (data-access layer).
"""
from datetime import datetime
from typing import Optional, List

from loguru import logger

from app.config import get_settings
from app.db.mongodb import get_users_collection, get_transactions_collection
from app.db.redis_client import (
    cache_user_profile,
    get_cached_user_profile,
    invalidate_user_cache,
)

settings = get_settings()


# ── Users ───────────────────────────────────────────────────────────────────

async def create_user(
    email: str,
    user_id: str,
    voice_embedding: str,
    voice_embedding_shape: list,
    voice_embedding_version: str,
    face_embedding: str,
    face_embedding_shape: list,
    face_embedding_version: str,
    balance: float = None,
) -> dict:
    users = get_users_collection()
    now = datetime.utcnow()
    doc = {
        "email": email,
        "user_id": user_id,
        "balance": balance or settings.DEFAULT_BALANCE,
        "voice_embedding": voice_embedding,
        "voice_embedding_shape": voice_embedding_shape,
        "voice_embedding_version": voice_embedding_version,
        "face_embedding": face_embedding,
        "face_embedding_shape": face_embedding_shape,
        "face_embedding_version": face_embedding_version,
        "created_at": now,
        "updated_at": now,
    }
    result = await users.insert_one(doc)
    doc["_id"] = str(result.inserted_id)
    logger.info(f"User created: {email}")
    return doc


async def get_user_by_email(email: str, use_cache: bool = True) -> Optional[dict]:
    if use_cache:
        cached = await get_cached_user_profile(email)
        if cached:
            return cached
    users = get_users_collection()
    user = await users.find_one({"email": email})
    if user:
        user["_id"] = str(user["_id"])
        if use_cache:
            await cache_user_profile(email, user)
    return user


async def get_user_by_identifier(identifier: str) -> Optional[dict]:
    """Search by user_id OR email (case-insensitive)."""
    users = get_users_collection()
    user = await users.find_one({
        "$or": [
            {"user_id": {"$regex": f"^{identifier}$", "$options": "i"}},
            {"email": {"$regex": f"^{identifier}$", "$options": "i"}},
        ]
    })
    if user:
        user["_id"] = str(user["_id"])
    return user


async def user_exists(email: str) -> bool:
    return await get_users_collection().count_documents({"email": email}) > 0


async def update_user_balance(email: str, new_balance: float) -> bool:
    result = await get_users_collection().update_one(
        {"email": email},
        {"$set": {"balance": new_balance, "updated_at": datetime.utcnow()}},
    )
    if result.modified_count:
        await invalidate_user_cache(email)
        return True
    return False


# ── Transactions ────────────────────────────────────────────────────────────

async def create_transaction(
    acc_email: str,
    transaction_type: str,
    amount: float,
    sent_to_email: str = None,
) -> dict:
    txns = get_transactions_collection()
    doc = {
        "acc_email": acc_email,
        "sent_to_email": sent_to_email,
        "transaction_type": transaction_type,
        "amount": amount,
        "timestamp": datetime.utcnow(),
    }
    result = await txns.insert_one(doc)
    doc["_id"] = str(result.inserted_id)
    doc["transaction_id"] = doc["_id"]
    logger.info(f"TX {transaction_type} ${amount:.2f} for {acc_email}")
    return doc


async def get_user_transactions(email: str, limit: int = 10, skip: int = 0) -> List[dict]:
    cursor = (
        get_transactions_collection()
        .find({"acc_email": email})
        .sort("timestamp", -1)
        .skip(skip)
        .limit(limit)
    )
    result = []
    async for tx in cursor:
        tx["_id"] = str(tx["_id"])
        tx["transaction_id"] = tx["_id"]
        result.append(tx)
    return result


async def get_transaction_count(email: str) -> int:
    return await get_transactions_collection().count_documents({"acc_email": email})


# ── Transfer logic ──────────────────────────────────────────────────────────

async def transfer_money(from_email: str, to_user_id: str, amount: float) -> dict:
    sender = await get_user_by_email(from_email)
    if not sender:
        return {"success": False, "error": "Sender not found"}
    if sender["balance"] < amount:
        return {"success": False, "error": "Insufficient balance"}

    recipient = await get_user_by_identifier(to_user_id)
    if not recipient:
        return {"success": False, "error": f"Recipient '{to_user_id}' not found"}
    if recipient["email"] == from_email:
        return {"success": False, "error": "Cannot transfer to yourself"}

    new_sender_bal = sender["balance"] - amount
    new_recip_bal = recipient["balance"] + amount

    await update_user_balance(from_email, new_sender_bal)
    await update_user_balance(recipient["email"], new_recip_bal)

    debit_tx = await create_transaction(from_email, "Debit", amount, recipient["email"])
    await create_transaction(recipient["email"], "Credit", amount, from_email)

    logger.info(f"Transfer OK: {from_email} → {to_user_id} ${amount:.2f}")
    return {
        "success": True,
        "message": f"Transferred ${amount:.2f} to {to_user_id}",
        "new_balance": new_sender_bal,
        "transaction_id": debit_tx["transaction_id"],
    }

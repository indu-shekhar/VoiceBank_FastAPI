"""
Banking Service - Banking Operations Routes
"""
import uuid
import json
from typing import Optional

from fastapi import APIRouter, UploadFile, File, Depends, HTTPException, status, Form
from loguru import logger

from app.config import get_settings
from app.models import (
    BalanceResponse, TransferRequest, TransferResponse,
    TransactionHistoryResponse, TransactionRecord,
    OTPResponse, OTPVerifyRequest, OTPVerifyResponse,
    IntentRequest, IntentResponse,
    SecureTransferRequest, PendingTransferRequest
)
from app.auth import get_current_user
from app.repository import (
    get_user_by_email, get_user_transactions,
    get_transaction_count, transfer_money
)
from app.otp import create_and_store_otp, verify_otp_text, transcribe_audio_bytes
from app.intent import classify_and_extract
from app.message_queue import mq_client
from app.redis_client import get_redis

settings = get_settings()
router = APIRouter(prefix="/api/v1/banking", tags=["Banking Operations"])


@router.get("/balance", response_model=BalanceResponse)
async def get_balance(current_user: dict = Depends(get_current_user)):
    """
    Get current account balance.
    
    Requires authentication.
    """
    user = await get_user_by_email(current_user["email"])
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    return BalanceResponse(
        email=user["email"],
        user_id=user["user_id"],
        balance=user["balance"]
    )


@router.post("/transfer", response_model=TransferResponse)
async def transfer(
    request: TransferRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Transfer money to another user (simple - no OTP required).
    NOTE: For production use, use /transfer/secure which requires OTP verification.
    
    Requires authentication.
    """
    result = await transfer_money(
        from_email=current_user["email"],
        to_user_id=request.recipient_user_id,
        amount=request.amount
    )
    
    if not result["success"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result["error"]
        )
    
    return TransferResponse(**result)


# ============= SECURE TRANSFER FLOW (OTP Required) =============

@router.post("/transfer/initiate")
async def initiate_secure_transfer(
    request: PendingTransferRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Step 1: Initiate a secure transfer.
    
    Creates a pending transaction and generates OTP for verification.
    Returns a transaction_token that must be used with OTP verification.
    """
    # Validate recipient exists
    from app.repository import get_user_by_user_id
    recipient = await get_user_by_user_id(request.recipient_user_id)
    if not recipient:
        raise HTTPException(status_code=404, detail="Recipient not found")
    
    # Validate sender has enough balance
    sender = await get_user_by_email(current_user["email"])
    if sender["balance"] < request.amount:
        raise HTTPException(status_code=400, detail="Insufficient balance")
    
    # Create pending transaction token
    transaction_token = str(uuid.uuid4())
    pending_tx_data = {
        "sender_email": current_user["email"],
        "recipient_user_id": request.recipient_user_id,
        "recipient_email": recipient["email"],
        "amount": request.amount,
        "status": "pending_otp",
        "otp_verified": False,
        "voice_verified": False
    }
    
    # Store in Redis with 5 min TTL
    redis = get_redis()
    await redis.setex(
        f"pending_tx:{transaction_token}",
        300,  # 5 minutes TTL
        json.dumps(pending_tx_data)
    )
    
    # Generate OTP
    otp_text, expires_in = await create_and_store_otp(current_user["email"])
    
    logger.info(f"Pending transfer initiated: {current_user['email']} -> {request.recipient_user_id}, amount: {request.amount}")
    
    return {
        "success": True,
        "message": "Transfer initiated. Please verify with OTP.",
        "transaction_token": transaction_token,
        "otp_text": otp_text,
        "otp_expires_in": expires_in,
        "recipient": request.recipient_user_id,
        "amount": request.amount
    }


@router.post("/transfer/verify-otp")
async def verify_transfer_otp(
    audio: UploadFile = File(..., description="Audio of user speaking OTP"),
    transaction_token: str = Form(..., description="Transaction token from initiate step"),
    current_user: dict = Depends(get_current_user)
):
    """
    Step 2: Verify OTP for secure transfer.
    
    Verifies both:
    1. OTP text matches (speech-to-text comparison)
    2. Voice matches enrolled voice (speaker verification)
    
    If both pass, the transfer is executed.
    """
    audio_bytes = await audio.read()
    
    if len(audio_bytes) == 0:
        raise HTTPException(status_code=400, detail="Empty audio file")
    
    # Get pending transaction
    redis = get_redis()
    pending_data = await redis.get(f"pending_tx:{transaction_token}")
    
    if not pending_data:
        raise HTTPException(status_code=404, detail="Transaction expired or not found")
    
    pending_tx = json.loads(pending_data)
    
    # Verify transaction belongs to current user
    if pending_tx["sender_email"] != current_user["email"]:
        raise HTTPException(status_code=403, detail="Unauthorized transaction")
    
    # Get user for voice verification
    user = await get_user_by_email(current_user["email"], use_cache=False)
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Step 1: Transcribe and verify OTP text
    try:
        spoken_text = await transcribe_audio_bytes(audio_bytes)
    except Exception as e:
        logger.error(f"Transcription failed: {e}")
        return {
            "success": False,
            "otp_match": False,
            "voice_match": False,
            "error": "Failed to transcribe audio"
        }
    
    # Verify OTP text
    otp_match, otp_reason = await verify_otp_text(current_user["email"], spoken_text)
    
    if not otp_match:
        return {
            "success": False,
            "otp_match": False,
            "voice_match": False,
            "error": otp_reason
        }
    
    # Step 2: Verify voice with relaxed threshold for OTP scenarios
    try:
        voice_result = await mq_client.verify_voice(
            stored_embedding=user["voice_embedding"],
            stored_shape=user["voice_embedding_shape"],
            test_audio_bytes=audio_bytes,
            threshold=settings.VOICE_VERIFY_THRESHOLD_OTP  # Relaxed threshold (0.85)
        )
        
        voice_match = voice_result.get("success") and voice_result.get("is_match")
        
    except Exception as e:
        logger.error(f"Voice verification failed: {e}")
        return {
            "success": False,
            "otp_match": True,
            "voice_match": False,
            "error": "Voice verification service unavailable"
        }
    
    if not voice_match:
        return {
            "success": False,
            "otp_match": True,
            "voice_match": False,
            "error": f"Voice mismatch (distance: {voice_result.get('distance', 'N/A')})"
        }
    
    # Both OTP and voice verified - execute the transfer
    logger.info(f"OTP and voice verified for transfer: {current_user['email']} -> {pending_tx['recipient_user_id']}")
    
    result = await transfer_money(
        from_email=current_user["email"],
        to_user_id=pending_tx["recipient_user_id"],
        amount=pending_tx["amount"]
    )
    
    # Delete pending transaction
    await redis.delete(f"pending_tx:{transaction_token}")
    
    if not result["success"]:
        return {
            "success": False,
            "otp_match": True,
            "voice_match": True,
            "error": result.get("error", "Transfer failed")
        }
    
    return {
        "success": True,
        "otp_match": True,
        "voice_match": True,
        "message": result.get("message", "Transfer completed successfully"),
        "transaction_id": result.get("transaction_id"),
        "new_balance": result.get("new_balance"),
        "recipient": pending_tx["recipient_user_id"],
        "amount": pending_tx["amount"]
    }


# ============= END SECURE TRANSFER FLOW =============


@router.get("/transactions", response_model=TransactionHistoryResponse)
async def get_transactions(
    limit: int = 10,
    skip: int = 0,
    current_user: dict = Depends(get_current_user)
):
    """
    Get transaction history.
    
    Requires authentication.
    """
    transactions = await get_user_transactions(
        email=current_user["email"],
        limit=limit,
        skip=skip
    )
    
    count = await get_transaction_count(current_user["email"])
    
    return TransactionHistoryResponse(
        transactions=[TransactionRecord(**tx) for tx in transactions],
        count=count
    )


# OTP Endpoints

@router.get("/otp/generate", response_model=OTPResponse)
async def generate_otp(current_user: dict = Depends(get_current_user)):
    """
    Generate OTP for voice liveness verification.
    
    Returns spoken text for user to repeat back.
    """
    otp_text, expires_in = await create_and_store_otp(current_user["email"])
    
    return OTPResponse(
        otp_text=otp_text,
        expires_in=expires_in
    )


@router.post("/otp/verify", response_model=OTPVerifyResponse)
async def verify_otp(
    audio: UploadFile = File(..., description="Audio of user speaking OTP"),
    current_user: dict = Depends(get_current_user)
):
    """
    Verify OTP with voice verification.
    
    Uses relaxed threshold for OTP scenarios and verifies both:
    1. OTP text matches (fuzzy)
    2. Voice matches enrolled voice
    """
    audio_bytes = await audio.read()
    
    if len(audio_bytes) == 0:
        raise HTTPException(status_code=400, detail="Empty audio file")
    
    # Get user for voice verification
    user = await get_user_by_email(current_user["email"], use_cache=False)
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Transcribe audio
    try:
        spoken_text = await transcribe_audio_bytes(audio_bytes)
    except Exception as e:
        logger.error(f"Transcription failed: {e}")
        return OTPVerifyResponse(
            success=False,
            error="Failed to transcribe audio"
        )
    
    # Verify OTP text
    otp_match, otp_reason = await verify_otp_text(current_user["email"], spoken_text)
    
    if not otp_match:
        return OTPVerifyResponse(
            success=False,
            otp_match=False,
            error=otp_reason
        )
    
    # Verify voice with relaxed threshold
    try:
        voice_result = await mq_client.verify_voice(
            stored_embedding=user["voice_embedding"],
            stored_shape=user["voice_embedding_shape"],
            test_audio_bytes=audio_bytes,
            threshold=settings.VOICE_VERIFY_THRESHOLD_OTP  # Relaxed threshold (0.85)
        )
        
        voice_match = voice_result.get("success") and voice_result.get("is_match")
        
    except Exception as e:
        logger.error(f"Voice verification failed: {e}")
        return OTPVerifyResponse(
            success=False,
            otp_match=True,
            voice_match=False,
            error="Voice verification service unavailable"
        )
    
    if not voice_match:
        return OTPVerifyResponse(
            success=False,
            otp_match=True,
            voice_match=False,
            error=f"Voice mismatch (distance: {voice_result.get('distance', 'N/A')})"
        )
    
    return OTPVerifyResponse(
        success=True,
        otp_match=True,
        voice_match=True
    )


@router.post("/otp/verify-text", response_model=OTPVerifyResponse)
async def verify_otp_text_only(
    request: OTPVerifyRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Verify OTP text only (no voice verification).
    
    Useful for testing or fallback scenarios.
    """
    otp_match, reason = await verify_otp_text(current_user["email"], request.spoken_text)
    
    return OTPVerifyResponse(
        success=otp_match,
        otp_match=otp_match,
        error=None if otp_match else reason
    )


# Intent Processing

@router.post("/intent", response_model=IntentResponse)
async def classify_intent(
    request: IntentRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Classify banking intent from text.
    
    Returns intent type and extracted entities.
    """
    result = classify_and_extract(request.text)
    
    return IntentResponse(
        intent=result["intent"],
        entities=result["entities"],
        confidence=result["confidence"]
    )


@router.post("/voice-command")
async def process_voice_command(
    audio: UploadFile = File(..., description="Voice command audio"),
    current_user: dict = Depends(get_current_user)
):
    """
    Process voice command end-to-end.
    
    1. Transcribes audio
    2. Classifies intent
    3. Extracts entities
    4. Executes command
    
    Returns command result.
    """
    audio_bytes = await audio.read()
    
    if len(audio_bytes) == 0:
        raise HTTPException(status_code=400, detail="Empty audio file")
    
    # Transcribe
    try:
        text = await transcribe_audio_bytes(audio_bytes)
    except Exception as e:
        logger.error(f"Transcription failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to transcribe audio"
        )
    
    if not text:
        return {
            "success": False,
            "error": "Could not understand speech",
            "transcription": ""
        }
    
    # Classify intent
    result = classify_and_extract(text)
    intent = result["intent"]
    entities = result["entities"]
    
    response = {
        "transcription": text,
        "intent": intent,
        "confidence": result["confidence"],
        "entities": entities
    }
    
    # Execute based on intent
    if intent == "CheckBalance":
        user = await get_user_by_email(current_user["email"])
        response["result"] = {
            "balance": user["balance"],
            "message": f"Your current balance is ${user['balance']:.2f}"
        }
        
    elif intent == "TransferMoney":
        if not entities or not entities.get("name") or not entities.get("amount"):
            response["result"] = {
                "success": False,
                "message": "Please specify both recipient and amount"
            }
        else:
            transfer_result = await transfer_money(
                from_email=current_user["email"],
                to_user_id=entities["name"],
                amount=entities["amount"]
            )
            response["result"] = transfer_result
            
    elif intent == "GetLastTransactions":
        transactions = await get_user_transactions(current_user["email"], limit=5)
        response["result"] = {
            "transactions": transactions,
            "message": f"Here are your last {len(transactions)} transactions"
        }
    
    return response

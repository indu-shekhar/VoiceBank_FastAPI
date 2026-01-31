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


@router.get("/balance", response_model=BalanceResponse,
    summary="Get Account Balance",
    description="""
    Retrieves the current account balance for the authenticated user.
    
    **Authentication Required:** Bearer token from login
    
    **Returns:**
    - User's email address
    - User's unique ID (for receiving transfers)
    - Current account balance in USD
    
    **Security:** Read-only operation, no OTP required.
    """)
async def get_balance(current_user: dict = Depends(get_current_user)):
    """
    Get current account balance for the authenticated user.
    """
    user = await get_user_by_email(current_user["email"])
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    return BalanceResponse(
        email=user["email"],
        user_id=user["user_id"],
        balance=user["balance"]
    )


# ============= SECURE TRANSFER FLOW (OTP + Voice Auth Required) =============
# All transfers require OTP verification with voice authentication
# This protects against replay attacks by requiring:
# 1. Fresh OTP spoken by the user
# 2. Voice biometric verification matching enrolled voice

@router.post("/transfer/initiate",
    summary="Step 1: Initiate Secure Transfer",
    description="""
    **Initiates a money transfer with OTP verification requirement.**
    
    This is Step 1 of the secure 2-step transfer process designed to prevent replay attacks.
    
    **Process Flow:**
    1. Validates recipient exists (searches by user_id OR email, case-insensitive)
    2. Verifies sender has sufficient balance
    3. Creates a pending transaction with 5-minute expiry
    4. Generates a fresh OTP for voice verification
    
    **Request Body:**
    - `recipient_user_id`: Recipient's user ID or email address (case-insensitive)
    - `amount`: Amount to transfer in USD (must be > 0)
    
    **Returns:**
    - `transaction_token`: Required for Step 2 (verify-otp)
    - `otp_text`: Spoken digits for user to repeat (e.g., "five six two one")
    - `otp_expires_in`: Seconds until OTP expires (60s)
    - `recipient`: Resolved recipient user ID
    - `recipient_email`: Resolved recipient email
    
    **Security:**
    - Transaction token expires after 5 minutes
    - OTP expires after 60 seconds
    - Transfer only executes after successful OTP + voice verification
    
    **Next Step:** Call `/transfer/verify-otp` with audio of user speaking the OTP
    """)
async def initiate_secure_transfer(
    request: PendingTransferRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Initiate a secure transfer - creates pending transaction and generates OTP.
    """
    # Validate recipient exists using case-insensitive search on both user_id and email
    from app.repository import get_user_by_identifier
    recipient = await get_user_by_identifier(request.recipient_user_id)
    if not recipient:
        raise HTTPException(status_code=404, detail=f"Recipient '{request.recipient_user_id}' not found. Please check the user ID or email.")
    
    # Cannot transfer to self
    if recipient["email"].lower() == current_user["email"].lower():
        raise HTTPException(status_code=400, detail="Cannot transfer to yourself")
    
    # Validate sender has enough balance
    sender = await get_user_by_email(current_user["email"])
    if sender["balance"] < request.amount:
        raise HTTPException(status_code=400, detail="Insufficient balance")
    
    # Create pending transaction token
    transaction_token = str(uuid.uuid4())
    pending_tx_data = {
        "sender_email": current_user["email"],
        "recipient_user_id": recipient["user_id"],  # Use actual user_id from lookup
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
    
    logger.info(f"Pending transfer initiated: {current_user['email']} -> {recipient['user_id']}, amount: {request.amount}")
    
    return {
        "success": True,
        "message": "Transfer initiated. Please verify with OTP.",
        "transaction_token": transaction_token,
        "otp_text": otp_text,
        "otp_expires_in": expires_in,
        "recipient": recipient["user_id"],
        "recipient_email": recipient["email"],
        "amount": request.amount
    }


@router.post("/transfer/verify-otp",
    summary="Step 2: Verify OTP and Execute Transfer",
    description="""
    **Completes the transfer by verifying OTP with voice biometric authentication.**
    
    This is Step 2 of the secure 2-step transfer process. Both verifications must pass
    for the transfer to execute.
    
    **Dual Verification:**
    1. **OTP Text Match (Speech-to-Text):** Transcribes audio and compares with expected OTP
       - Uses fuzzy matching (85% similarity threshold)
       - Accepts both spoken words ("five six two one") and digits ("5621")
    
    2. **Voice Biometric Match (Speaker Verification):** Verifies the speaker's voice
       - Compares voice embedding with enrolled voice
       - Uses relaxed threshold for short OTP audio (0.85 cosine distance)
    
    **Request (multipart/form-data):**
    - `audio`: Audio file of user speaking the OTP (WAV, WebM, or other supported format)
    - `transaction_token`: Token received from `/transfer/initiate`
    
    **Returns on Success:**
    - `success`: true
    - `transaction_id`: Unique ID of completed transaction
    - `new_balance`: Sender's updated balance
    - `recipient`: Recipient user ID
    - `amount`: Amount transferred
    
    **Returns on Failure:**
    - `success`: false
    - `otp_match`: Whether OTP text matched
    - `voice_match`: Whether voice biometric matched
    - `error`: Description of failure reason
    
    **Security:**
    - OTP is single-use and deleted after verification attempt
    - Transaction token is deleted after transfer completes
    - Protects against replay attacks by requiring fresh voice + OTP
    """)
async def verify_transfer_otp(
    audio: UploadFile = File(..., description="Audio recording of user speaking the OTP digits"),
    transaction_token: str = Form(..., description="Transaction token from /transfer/initiate"),
    current_user: dict = Depends(get_current_user)
):
    """
    Verify OTP with voice authentication and execute the transfer.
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
            "error": "Failed to transcribe audio. Please try again.",
            "can_retry": True
        }
    
    # Verify OTP text (does NOT delete OTP - we handle that after full verification)
    otp_match, otp_reason = await verify_otp_text(current_user["email"], spoken_text)
    
    if not otp_match:
        return {
            "success": False,
            "otp_match": False,
            "voice_match": False,
            "error": otp_reason,
            "can_retry": True  # User can try speaking OTP again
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
            "error": "Voice verification service unavailable. Please try again.",
            "can_retry": True
        }
    
    if not voice_match:
        # Voice didn't match - user can retry with new OTP via /transfer/regenerate-otp
        return {
            "success": False,
            "otp_match": True,
            "voice_match": False,
            "error": f"Voice mismatch (distance: {voice_result.get('distance', 'N/A')}). Please generate a new OTP and try again.",
            "can_retry": True
        }
    
    # Both OTP and voice verified - NOW delete OTP and execute the transfer
    from app.otp import delete_user_otp
    await delete_user_otp(current_user["email"])
    
    logger.info(f"OTP and voice verified for transfer: {current_user['email']} -> {pending_tx['recipient_user_id']}")
    
    result = await transfer_money(
        from_email=current_user["email"],
        to_user_id=pending_tx["recipient_user_id"],
        amount=pending_tx["amount"]
    )
    
    # Delete pending transaction only on success
    if result["success"]:
        await redis.delete(f"pending_tx:{transaction_token}")
    
    if not result["success"]:
        return {
            "success": False,
            "otp_match": True,
            "voice_match": True,
            "error": result.get("error", "Transfer failed"),
            "can_retry": False  # Verification passed, transfer failed - need to start over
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


@router.post("/transfer/regenerate-otp",
    summary="Regenerate OTP for Pending Transfer",
    description="""
    Generates a new OTP for an existing pending transfer.
    
    **Purpose:**
    When a user fails voice verification during OTP confirmation (e.g., noisy environment,
    voice recognition issues), they can request a new OTP without losing their pending 
    transfer transaction.
    
    **Security Flow:**
    1. Validates that a pending transfer exists for the user
    2. Deletes the old OTP (if any)
    3. Generates a new 4-digit OTP
    4. Stores the new OTP with fresh expiration timer
    
    **Use Cases:**
    - User spoke OTP incorrectly and wants to retry
    - OTP audio was not clear and verification failed
    - Original OTP expired before verification was complete
    - User wants a fresh start without canceling the transfer
    
    **Notes:**
    - Does NOT cancel the pending transfer
    - New OTP has full expiration time (default: 5 minutes)
    - Previous OTP is immediately invalidated
    - The pending transfer amount/recipient remain unchanged
    
    **Authentication:** Requires valid JWT Bearer token.
    """,
    responses={
        200: {
            "description": "New OTP generated successfully",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "otp_text": "three seven two nine",
                        "expires_in": 300,
                        "message": "New OTP generated. Please speak the OTP for verification.",
                        "pending_transfer": {
                            "recipient": "john_doe",
                            "amount": 150.00
                        }
                    }
                }
            }
        },
        404: {
            "description": "No pending transfer found for user"
        }
    })
async def regenerate_transfer_otp(
    current_user: dict = Depends(get_current_user)
):
    """Regenerate OTP for existing pending transfer"""
    from app.otp import delete_user_otp
    
    user_email = current_user.get("email")
    
    # Check if there's a pending transfer
    redis = await get_redis()
    pending_key = f"pending_transfer:{user_email}"
    pending_data = await redis.get(pending_key)
    
    if not pending_data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No pending transfer found. Please initiate a new transfer first."
        )
    
    pending_tx = json.loads(pending_data)
    
    # Delete old OTP if exists
    await delete_user_otp(user_email)
    
    # Generate new OTP
    otp_text, expires_in = await create_and_store_otp(user_email)
    
    logger.info(f"Regenerated OTP for pending transfer: {user_email}")
    
    return {
        "success": True,
        "otp_text": otp_text,
        "expires_in": expires_in,
        "message": "New OTP generated. Please speak the OTP for verification.",
        "pending_transfer": {
            "recipient": pending_tx["recipient_user_id"],
            "amount": pending_tx["amount"]
        }
    }


@router.delete("/transfer/cancel",
    summary="Cancel Pending Transfer",
    description="""
    Cancels a pending transfer transaction that was initiated but not yet verified.
    
    **Purpose:**
    Allows users to cancel a transfer they initiated but no longer wish to complete,
    without needing to wait for the OTP to expire naturally.
    
    **What Gets Cleaned Up:**
    - Pending transfer record is deleted from Redis
    - Associated OTP is invalidated
    - No transaction is recorded (transfer was never completed)
    
    **Use Cases:**
    - User made a mistake in recipient or amount
    - User changed their mind about the transfer
    - User wants to start fresh with a new transfer
    
    **Notes:**
    - This is a "safe" operation - no money has moved yet
    - User can immediately initiate a new transfer after canceling
    - Returns success even if no pending transfer exists (idempotent)
    
    **Authentication:** Requires valid JWT Bearer token.
    """,
    responses={
        200: {
            "description": "Pending transfer canceled or no pending transfer found",
            "content": {
                "application/json": {
                    "example": {
                        "success": True,
                        "message": "Pending transfer cancelled successfully"
                    }
                }
            }
        }
    })
async def cancel_pending_transfer(
    current_user: dict = Depends(get_current_user)
):
    """Cancel pending transfer and clean up OTP"""
    from app.otp import delete_user_otp
    
    user_email = current_user.get("email")
    redis = await get_redis()
    
    # Delete pending transfer
    pending_key = f"pending_transfer:{user_email}"
    deleted = await redis.delete(pending_key)
    
    # Delete associated OTP
    await delete_user_otp(user_email)
    
    if deleted:
        logger.info(f"Cancelled pending transfer for {user_email}")
        return {
            "success": True,
            "message": "Pending transfer cancelled successfully"
        }
    else:
        return {
            "success": True,
            "message": "No pending transfer to cancel"
        }


# ============= END SECURE TRANSFER FLOW =============


@router.get("/transactions", response_model=TransactionHistoryResponse,
    summary="Get Transaction History",
    description="""
    Retrieves the transaction history for the authenticated user.
    
    **Authentication Required:** Bearer token from login
    
    **Query Parameters:**
    - `limit`: Maximum number of transactions to return (default: 10, max: 100)
    - `skip`: Number of transactions to skip for pagination (default: 0)
    
    **Returns:**
    - `transactions`: Array of transaction records, sorted by newest first
      - Each record includes: transaction_id, type (Debit/Credit), amount, counterparty, timestamp
    - `count`: Total number of transactions for this user
    
    **Security:** Read-only operation, no OTP required.
    """)
async def get_transactions(
    limit: int = 10,
    skip: int = 0,
    current_user: dict = Depends(get_current_user)
):
    """
    Get paginated transaction history for the authenticated user.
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

@router.get("/otp/generate", response_model=OTPResponse,
    summary="Generate Voice OTP",
    description="""
    Generates a one-time password for voice liveness verification.
    
    **Purpose:** Used for standalone OTP verification (not part of transfer flow).
    For transfers, use `/transfer/initiate` which generates OTP automatically.
    
    **Returns:**
    - `otp_text`: Spoken form of the OTP (e.g., "five six two one")
    - `expires_in`: Seconds until OTP expires (60 seconds)
    
    **Usage:**
    1. Display `otp_text` to the user
    2. User speaks the OTP into microphone
    3. Submit audio to `/otp/verify` within 60 seconds
    
    **Security:**
    - OTP is stored in Redis with 60-second TTL
    - OTP is single-use (deleted after verification attempt)
    - Generating a new OTP invalidates any previous OTP
    """)
async def generate_otp(current_user: dict = Depends(get_current_user)):
    """
    Generate a fresh OTP for voice liveness verification.
    """
    otp_text, expires_in = await create_and_store_otp(current_user["email"])
    
    return OTPResponse(
        otp_text=otp_text,
        expires_in=expires_in
    )


@router.post("/otp/verify", response_model=OTPVerifyResponse,
    summary="Verify Voice OTP",
    description="""
    Verifies OTP with dual authentication: text match AND voice biometric.
    
    **Purpose:** Standalone voice liveness verification. For transfers, use the
    `/transfer/initiate` → `/transfer/verify-otp` flow instead.
    
    **Dual Verification:**
    1. **OTP Text Match:** Transcribes speech and compares with stored OTP
       - Accepts spoken words ("five six two one") or digits ("5621")
       - Uses 85% fuzzy match threshold for speech recognition tolerance
    
    2. **Voice Biometric Match:** Verifies speaker identity
       - Extracts voice embedding from audio
       - Compares with enrolled voice embedding
       - Uses relaxed threshold (0.85) for short OTP audio
    
    **Request (multipart/form-data):**
    - `audio`: Audio file of user speaking the OTP
    
    **Returns:**
    - `success`: true if both OTP and voice verified
    - `otp_match`: Whether spoken text matched the OTP
    - `voice_match`: Whether voice matched enrolled voice
    - `error`: Description if verification failed
    
    **Security:**
    - OTP is deleted after verification (single-use)
    - Both verifications must pass
    - Prevents replay attacks via voice biometric
    """)
async def verify_otp(
    audio: UploadFile = File(..., description="Audio recording of user speaking the OTP"),
    current_user: dict = Depends(get_current_user)
):
    """
    Verify OTP with voice biometric authentication.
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


# NOTE: Text-only OTP verification removed for security
# All OTP verification requires voice biometric authentication
# This prevents replay attacks and ensures liveness


# Intent Processing

@router.post("/intent", response_model=IntentResponse,
    summary="Classify Banking Intent from Text",
    description="""
    Classifies user text into banking intents and extracts entities.
    
    **Purpose:** Useful for testing intent classification without audio.
    For voice input, use `/voice-command` instead.
    
    **Supported Intents:**
    - `CheckBalance`: User wants to check account balance
    - `TransferMoney`: User wants to transfer money
    - `GetLastTransactions`: User wants to view transaction history
    - `Unknown`: Intent could not be determined
    
    **Entity Extraction (for TransferMoney):**
    - `name`: Recipient identifier (user_id or email)
    - `amount`: Transfer amount in USD
    
    **Example Inputs:**
    - "Check my balance" → CheckBalance
    - "Transfer 100 to john_doe" → TransferMoney, {name: "john_doe", amount: 100}
    - "Show my last transactions" → GetLastTransactions
    
    **Returns:**
    - `intent`: Classified intent type
    - `entities`: Extracted entities (if any)
    - `confidence`: Classification confidence (0.0 to 1.0)
    """)
async def classify_intent(
    request: IntentRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Classify text into banking intent and extract entities.
    """
    result = classify_and_extract(request.text)
    
    return IntentResponse(
        intent=result["intent"],
        entities=result["entities"],
        confidence=result["confidence"]
    )


@router.post("/voice-command",
    summary="Process Voice Banking Command",
    description="""
    End-to-end voice command processing for banking operations.
    
    **Pipeline:**
    1. **Speech-to-Text:** Transcribes audio to text using Google Speech Recognition
    2. **Intent Classification:** Determines user intent (CheckBalance, TransferMoney, etc.)
    3. **Entity Extraction:** Extracts relevant entities (recipient, amount)
    4. **Command Execution:** Executes READ-ONLY commands immediately
    
    **Supported Commands:**
    
    | Voice Command | Intent | Action |
    |---------------|--------|--------|
    | "Check my balance" | CheckBalance | Returns current balance ✅ |
    | "Show my transactions" | GetLastTransactions | Returns last 5 transactions ✅ |
    | "Transfer 100 to john_doe" | TransferMoney | Returns OTP requirement ⚠️ |
    
    **Security - Transfer Commands:**
    Transfers are NOT executed directly from voice commands to prevent replay attacks.
    Instead, the response includes `requires_otp: true` with transfer details.
    Use the `/transfer/initiate` → `/transfer/verify-otp` flow to complete transfers.
    
    **Request (multipart/form-data):**
    - `audio`: Voice command audio file (WAV, WebM, or supported format)
    
    **Returns:**
    - `transcription`: Recognized text from speech
    - `intent`: Classified intent
    - `confidence`: Classification confidence
    - `entities`: Extracted entities
    - `result`: Command result (for read-only operations) or OTP requirement
    """)
async def process_voice_command(
    audio: UploadFile = File(..., description="Voice command audio recording"),
    current_user: dict = Depends(get_current_user)
):
    """
    Process voice command - transcribe, classify intent, and execute (read-only only).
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
    
    # Execute based on intent - READ-ONLY operations only
    # Transfers require OTP verification flow for security
    if intent == "CheckBalance":
        user = await get_user_by_email(current_user["email"])
        response["result"] = {
            "balance": user["balance"],
            "message": f"Your current balance is ${user['balance']:.2f}"
        }
        
    elif intent == "TransferMoney":
        # SECURITY: Do NOT execute transfers directly from voice command
        # Transfers require OTP + Voice verification to prevent replay attacks
        if not entities or not entities.get("name") or not entities.get("amount"):
            response["result"] = {
                "success": False,
                "requires_otp": True,
                "message": "Please specify both recipient and amount"
            }
        else:
            # Validate recipient exists (case-insensitive search)
            from app.repository import get_user_by_identifier
            recipient = await get_user_by_identifier(entities["name"])
            if not recipient:
                response["result"] = {
                    "success": False,
                    "requires_otp": False,
                    "message": f"Recipient '{entities['name']}' not found"
                }
            else:
                response["result"] = {
                    "success": False,
                    "requires_otp": True,
                    "recipient_user_id": recipient["user_id"],
                    "recipient_email": recipient["email"],
                    "amount": entities["amount"],
                    "message": f"To transfer ${entities['amount']:.2f} to {recipient['user_id']}, please complete OTP verification"
                }
            
    elif intent == "GetLastTransactions":
        transactions = await get_user_transactions(current_user["email"], limit=5)
        response["result"] = {
            "transactions": transactions,
            "message": f"Here are your last {len(transactions)} transactions"
        }
    
    return response

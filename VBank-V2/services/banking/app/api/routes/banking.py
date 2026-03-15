"""
Banking Service — Banking operations routes.

Endpoint summary:
  GET  /balance                 — account balance
  POST /transfer/initiate       — start OTP-secured transfer
  POST /transfer/verify-otp     — verify OTP + voice → execute transfer
  POST /transfer/regenerate-otp — regenerate OTP for pending transfer
  DEL  /transfer/cancel         — cancel pending transfer
  GET  /transactions            — paginated history
  GET  /otp/generate            — standalone OTP
  POST /otp/verify              — standalone OTP + voice verify
  POST /intent                  — classify text intent
  POST /voice-command           — speech-to-text → intent → action
"""
import uuid
import json

from fastapi import APIRouter, UploadFile, File, Depends, HTTPException, status, Form
from loguru import logger

from app.config import get_settings
from app.api.schemas import (
    BalanceResponse,
    TransactionHistoryResponse,
    TransactionRecord,
    OTPResponse,
    OTPVerifyResponse,
    IntentRequest,
    IntentResponse,
    PendingTransferRequest,
    TransferInitiateResponse,
    TransferVerifyResponse,
    VoiceCommandResponse,
)
from app.core.auth import get_current_user
from app.db.repository import (
    get_user_by_email,
    get_user_by_identifier,
    get_user_transactions,
    get_transaction_count,
    transfer_money,
)
from app.core.otp import create_and_store_otp, verify_otp_text, transcribe_audio_bytes, delete_user_otp
from app.core.intent import classify_and_extract
from app.core.biometric_client import verify_voice
from app.db.redis_client import get_redis

settings = get_settings()
router = APIRouter(prefix="/api/v1/banking", tags=["Banking Operations"])


# ── Balance ─────────────────────────────────────────────────────────────────

@router.get("/balance", response_model=BalanceResponse, summary="Get account balance")
async def get_balance(current_user: dict = Depends(get_current_user)):
    user = await get_user_by_email(current_user["email"])
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return BalanceResponse(email=user["email"], user_id=user["user_id"], balance=user["balance"])


# =============================================================================
# Secure Transfer Flow  (OTP + Voice required)
# =============================================================================

@router.post(
    "/transfer/initiate",
    response_model=TransferInitiateResponse,
    summary="Step 1 — Initiate transfer (generates OTP)",
    description="""
Validates recipient, checks balance, stores a pending-tx in Redis (5 min TTL),
and returns a fresh OTP the user must speak back.

**Next:** POST /transfer/verify-otp with audio of the spoken OTP.
""",
)
async def initiate_secure_transfer(
    request: PendingTransferRequest,
    current_user: dict = Depends(get_current_user),
):
    recipient = await get_user_by_identifier(request.recipient_user_id)
    if not recipient:
        raise HTTPException(status_code=404, detail=f"Recipient '{request.recipient_user_id}' not found")
    if recipient["email"].lower() == current_user["email"].lower():
        raise HTTPException(status_code=400, detail="Cannot transfer to yourself")

    sender = await get_user_by_email(current_user["email"])
    if sender["balance"] < request.amount:
        raise HTTPException(status_code=400, detail="Insufficient balance")

    token = str(uuid.uuid4())
    pending = {
        "sender_email": current_user["email"],
        "recipient_user_id": recipient["user_id"],
        "recipient_email": recipient["email"],
        "amount": request.amount,
    }
    redis = get_redis()
    await redis.setex(f"pending_tx:{token}", settings.PENDING_TX_TTL, json.dumps(pending))

    otp_text, expires_in = await create_and_store_otp(current_user["email"])

    return TransferInitiateResponse(
        success=True,
        message="Transfer initiated — please verify with OTP.",
        transaction_token=token,
        otp_text=otp_text,
        otp_expires_in=expires_in,
        recipient=recipient["user_id"],
        recipient_email=recipient["email"],
        amount=request.amount,
    )


@router.post(
    "/transfer/verify-otp",
    response_model=TransferVerifyResponse,
    summary="Step 2 — Verify OTP + voice → execute transfer",
    description="""
Transcribes the spoken OTP, validates it, verifies voice biometrics,
then executes the transfer atomically.
""",
)
async def verify_transfer_otp(
    audio: UploadFile = File(..., description="Audio of the spoken OTP"),
    transaction_token: str = Form(..., description="Token from /transfer/initiate"),
    current_user: dict = Depends(get_current_user),
):
    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Empty audio file")

    redis = get_redis()
    raw = await redis.get(f"pending_tx:{transaction_token}")
    if not raw:
        raise HTTPException(status_code=404, detail="Transaction expired or not found")

    pending = json.loads(raw)
    if pending["sender_email"] != current_user["email"]:
        raise HTTPException(status_code=403, detail="Unauthorized transaction")

    user = await get_user_by_email(current_user["email"], use_cache=False)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # 1) Transcribe & verify OTP text
    try:
        spoken = await transcribe_audio_bytes(audio_bytes)
    except Exception as e:
        logger.error(f"Transcription failed: {e}")
        return TransferVerifyResponse(success=False, otp_match=False, voice_match=False, error="Transcription failed — try again.", can_retry=True)

    otp_ok, otp_reason = await verify_otp_text(current_user["email"], spoken)
    if not otp_ok:
        return TransferVerifyResponse(success=False, otp_match=False, voice_match=False, error=otp_reason, can_retry=True)

    # 2) Voice biometric verification (relaxed threshold)
    try:
        vr = await verify_voice(
            stored_embedding=user["voice_embedding"],
            stored_shape=user["voice_embedding_shape"],
            test_audio_bytes=audio_bytes,
            threshold=settings.VOICE_VERIFY_THRESHOLD_OTP,
        )
        voice_ok = vr.get("success") and vr.get("is_match")
    except Exception as e:
        logger.error(f"Voice verify error: {e}")
        return TransferVerifyResponse(success=False, otp_match=True, voice_match=False, error="Voice service unavailable.", can_retry=True)

    if not voice_ok:
        return TransferVerifyResponse(success=False, otp_match=True, voice_match=False, error=f"Voice mismatch (distance: {vr.get('distance', 'N/A')}). Regenerate OTP and retry.", can_retry=True)

    # Both pass — execute
    await delete_user_otp(current_user["email"])
    result = await transfer_money(current_user["email"], pending["recipient_user_id"], pending["amount"])

    if result["success"]:
        await redis.delete(f"pending_tx:{transaction_token}")

    if not result["success"]:
        return TransferVerifyResponse(success=False, otp_match=True, voice_match=True, error=result.get("error"), can_retry=False)

    return TransferVerifyResponse(
        success=True,
        otp_match=True,
        voice_match=True,
        message=result["message"],
        transaction_id=result["transaction_id"],
        new_balance=result["new_balance"],
        recipient=pending["recipient_user_id"],
        amount=pending["amount"],
    )


@router.post("/transfer/regenerate-otp", summary="Regenerate OTP for pending transfer")
async def regenerate_transfer_otp(
    transaction_token: str = Form(..., description="Token from /transfer/initiate"),
    current_user: dict = Depends(get_current_user),
):
    redis = get_redis()
    raw = await redis.get(f"pending_tx:{transaction_token}")
    if not raw:
        raise HTTPException(status_code=404, detail="No pending transfer found")

    pending = json.loads(raw)
    if pending["sender_email"] != current_user["email"]:
        raise HTTPException(status_code=403, detail="Unauthorized")

    await delete_user_otp(current_user["email"])
    otp_text, expires_in = await create_and_store_otp(current_user["email"])

    return {
        "success": True,
        "otp_text": otp_text,
        "expires_in": expires_in,
        "message": "New OTP generated.",
        "pending_transfer": {"recipient": pending["recipient_user_id"], "amount": pending["amount"]},
    }


@router.delete("/transfer/cancel", summary="Cancel pending transfer")
async def cancel_pending_transfer(
    transaction_token: str = Form(..., description="Token from /transfer/initiate"),
    current_user: dict = Depends(get_current_user),
):
    redis = get_redis()
    deleted = await redis.delete(f"pending_tx:{transaction_token}")
    await delete_user_otp(current_user["email"])
    msg = "Pending transfer cancelled" if deleted else "No pending transfer to cancel"
    return {"success": True, "message": msg}


# ── Transactions ────────────────────────────────────────────────────────────

@router.get("/transactions", response_model=TransactionHistoryResponse, summary="Transaction history")
async def get_transactions(limit: int = 10, skip: int = 0, current_user: dict = Depends(get_current_user)):
    txns = await get_user_transactions(current_user["email"], limit=limit, skip=skip)
    count = await get_transaction_count(current_user["email"])
    return TransactionHistoryResponse(transactions=[TransactionRecord(**t) for t in txns], count=count)


# ── OTP (standalone) ───────────────────────────────────────────────────────

@router.get("/otp/generate", response_model=OTPResponse, summary="Generate OTP")
async def generate_otp(current_user: dict = Depends(get_current_user)):
    text, ttl = await create_and_store_otp(current_user["email"])
    return OTPResponse(otp_text=text, expires_in=ttl)


@router.post("/otp/verify", response_model=OTPVerifyResponse, summary="Verify OTP + voice")
async def verify_otp(
    audio: UploadFile = File(..., description="Audio of spoken OTP"),
    current_user: dict = Depends(get_current_user),
):
    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Empty audio file")

    user = await get_user_by_email(current_user["email"], use_cache=False)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    try:
        spoken = await transcribe_audio_bytes(audio_bytes)
    except Exception as e:
        logger.error(f"Transcription error: {e}")
        return OTPVerifyResponse(success=False, error="Transcription failed")

    ok, reason = await verify_otp_text(current_user["email"], spoken)
    if not ok:
        return OTPVerifyResponse(success=False, otp_match=False, error=reason)

    try:
        vr = await verify_voice(user["voice_embedding"], user["voice_embedding_shape"], test_audio_bytes=audio_bytes, threshold=settings.VOICE_VERIFY_THRESHOLD_OTP)
        voice_ok = vr.get("success") and vr.get("is_match")
    except Exception as e:
        logger.error(f"Voice verify error: {e}")
        return OTPVerifyResponse(success=False, otp_match=True, voice_match=False, error="Voice service unavailable")

    if not voice_ok:
        return OTPVerifyResponse(success=False, otp_match=True, voice_match=False, error=f"Voice mismatch (dist: {vr.get('distance', 'N/A')})")

    await delete_user_otp(current_user["email"])
    return OTPVerifyResponse(success=True, otp_match=True, voice_match=True)


# ── Intent ──────────────────────────────────────────────────────────────────

@router.post("/intent", response_model=IntentResponse, summary="Classify text intent")
async def classify_intent(request: IntentRequest, current_user: dict = Depends(get_current_user)):
    r = classify_and_extract(request.text)
    return IntentResponse(intent=r["intent"], entities=r["entities"], confidence=r["confidence"])


# ── Voice command ───────────────────────────────────────────────────────────

@router.post("/voice-command", response_model=VoiceCommandResponse, summary="Process voice banking command")
async def process_voice_command(
    audio: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
):
    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Empty audio file")

    try:
        text = await transcribe_audio_bytes(audio_bytes)
    except Exception as e:
        logger.error(f"Transcription error: {e}")
        raise HTTPException(status_code=500, detail="Transcription failed")

    if not text:
        return VoiceCommandResponse(success=False, error="Could not understand speech", transcription="", intent="unknown")

    r = classify_and_extract(text)
    result = None

    if r["intent"] == "CheckBalance":
        u = await get_user_by_email(current_user["email"])
        result = {"balance": u["balance"], "message": f"Your balance is ${u['balance']:.2f}"}

    elif r["intent"] == "TransferMoney":
        ent = r["entities"]
        if not ent or not ent.get("name") or not ent.get("amount"):
            result = {"requires_otp": True, "message": "Please specify recipient and amount"}
        else:
            recip = await get_user_by_identifier(ent["name"])
            if not recip:
                result = {"requires_otp": False, "message": f"Recipient '{ent['name']}' not found"}
            else:
                result = {
                    "requires_otp": True,
                    "recipient_user_id": recip["user_id"],
                    "recipient_email": recip["email"],
                    "amount": ent["amount"],
                    "message": f"To transfer ${ent['amount']:.2f} to {recip['user_id']}, complete OTP verification via /transfer/initiate",
                }

    elif r["intent"] == "GetLastTransactions":
        txns = await get_user_transactions(current_user["email"], limit=5)
        result = {"transactions": txns, "message": f"Last {len(txns)} transactions"}

    return VoiceCommandResponse(
        transcription=text,
        intent=r["intent"],
        confidence=r["confidence"],
        entities=r["entities"],
        result=result,
    )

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
from app.core.indic_pipeline import transcribe_and_translate, translate_text_to_english, detect_script_language
from app.db.redis_client import (
    get_redis,
    check_rate_limit,
    acquire_transfer_lock,
    release_transfer_lock,
    get_idempotency_result,
    set_idempotency_result,
)
from app.utils.validation import read_and_validate_upload

settings = get_settings()
router = APIRouter(prefix="/api/v1/banking", tags=["Banking Operations"])


async def _create_pending_transfer_with_otp(sender_email: str, request: PendingTransferRequest) -> TransferInitiateResponse:
    recipient = await get_user_by_identifier(request.recipient_user_id)
    if not recipient:
        raise HTTPException(status_code=404, detail=f"Recipient '{request.recipient_user_id}' not found")
    if recipient["email"].lower() == sender_email.lower():
        raise HTTPException(status_code=400, detail="Cannot transfer to yourself")

    sender = await get_user_by_email(sender_email)
    if not sender:
        raise HTTPException(status_code=404, detail="User not found")
    if sender["balance"] < request.amount:
        raise HTTPException(status_code=400, detail="Insufficient balance")

    token = str(uuid.uuid4())
    pending = {
        "sender_email": sender_email,
        "recipient_user_id": recipient["user_id"],
        "recipient_email": recipient["email"],
        "amount": request.amount,
    }
    redis = get_redis()
    await redis.setex(f"pending_tx:{token}", settings.PENDING_TX_TTL, json.dumps(pending))

    otp_text, expires_in = await create_and_store_otp(sender_email)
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
    return await _create_pending_transfer_with_otp(current_user["email"], request)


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
    idempotency_key: str = Form(..., min_length=8, max_length=128, description="Client-provided idempotency key"),
    current_user: dict = Depends(get_current_user),
):
    allowed, retry_after = await check_rate_limit(
        key=f"otp_verify_transfer:{current_user['email'].lower()}",
        limit=settings.OTP_VERIFY_RATE_LIMIT_ATTEMPTS,
        window_seconds=settings.OTP_VERIFY_RATE_LIMIT_WINDOW_SECONDS,
    )
    if not allowed:
        raise HTTPException(status_code=429, detail=f"Too many OTP attempts. Retry after {retry_after}s")

    cached = await get_idempotency_result("transfer_verify", current_user["email"], idempotency_key)
    if cached:
        return TransferVerifyResponse(**cached)

    lock_acquired = await acquire_transfer_lock(transaction_token)
    if not lock_acquired:
        raise HTTPException(status_code=409, detail="Transfer is already being processed")

    audio_bytes = await read_and_validate_upload(
        audio,
        field_name="audio",
        allowed_mime_types=settings.get_allowed_audio_mime_types(),
        max_bytes=settings.MAX_AUDIO_FILE_BYTES,
    )

    try:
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

        response = TransferVerifyResponse(
            success=True,
            otp_match=True,
            voice_match=True,
            message=result["message"],
            transaction_id=result["transaction_id"],
            new_balance=result["new_balance"],
            recipient=pending["recipient_user_id"],
            amount=pending["amount"],
        )
        await set_idempotency_result(
            "transfer_verify",
            current_user["email"],
            idempotency_key,
            response.model_dump(),
            settings.IDEMPOTENCY_TTL_SECONDS,
        )
        return response
    finally:
        await release_transfer_lock(transaction_token)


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
    allowed, retry_after = await check_rate_limit(
        key=f"otp_verify:{current_user['email'].lower()}",
        limit=settings.OTP_VERIFY_RATE_LIMIT_ATTEMPTS,
        window_seconds=settings.OTP_VERIFY_RATE_LIMIT_WINDOW_SECONDS,
    )
    if not allowed:
        raise HTTPException(status_code=429, detail=f"Too many OTP attempts. Retry after {retry_after}s")

    audio_bytes = await read_and_validate_upload(
        audio,
        field_name="audio",
        allowed_mime_types=settings.get_allowed_audio_mime_types(),
        max_bytes=settings.MAX_AUDIO_FILE_BYTES,
    )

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
    text = request.text
    # Detect and translate Indian language text before classification.
    # Explicit language code takes priority; otherwise auto-detect from Unicode script.
    src_lang = request.language or detect_script_language(text)
    if src_lang and src_lang != "en":
        text = await translate_text_to_english(text, src_lang)
    r = classify_and_extract(text)
    return IntentResponse(intent=r["intent"], entities=r["entities"], confidence=r["confidence"])


# ── Voice command ───────────────────────────────────────────────────────────

@router.post("/voice-command", response_model=VoiceCommandResponse, summary="Process voice banking command")
async def process_voice_command(
    audio: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
):
    audio_bytes = await read_and_validate_upload(
        audio,
        field_name="audio",
        allowed_mime_types=settings.get_allowed_audio_mime_types(),
        max_bytes=settings.MAX_AUDIO_FILE_BYTES,
    )

    user = await get_user_by_email(current_user["email"], use_cache=False)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Voice verification is mandatory before classifying intent.
    vr = await verify_voice(
        stored_embedding=user["voice_embedding"],
        stored_shape=user["voice_embedding_shape"],
        test_audio_bytes=audio_bytes,
        threshold=settings.VOICE_VERIFY_THRESHOLD,
    )
    voice_ok = vr.get("success") and vr.get("is_match")
    if not voice_ok:
        err = vr.get("error") or f"Voice mismatch (distance: {vr.get('distance', 'N/A')})"
        return VoiceCommandResponse(
            success=False,
            error=f"Voice verification failed: {err}",
            transcription="",
            intent="unknown",
        )

    # Multilingual STT + translation: transcription is in native script,
    # text is the English translation used for intent classification.
    try:
        text, detected_lang = await transcribe_and_translate(audio_bytes)
    except Exception as e:
        logger.error(f"Multilingual pipeline error: {e}")
        raise HTTPException(status_code=500, detail="Speech processing failed")

    if not text:
        return VoiceCommandResponse(
            success=False,
            error="Could not understand speech",
            transcription="",
            detected_language=None,
            intent="unknown",
        )

    r = classify_and_extract(text)
    result = None

    if r["intent"] == "CheckBalance":
        result = {"balance": user["balance"], "message": f"Your balance is ${user['balance']:.2f}"}

    elif r["intent"] == "TransferMoney":
        ent = r["entities"]
        if not ent or not ent.get("name") or not ent.get("amount"):
            result = {"requires_otp": True, "message": "Please specify recipient and amount"}
        else:
            try:
                init = await _create_pending_transfer_with_otp(
                    current_user["email"],
                    PendingTransferRequest(recipient_user_id=ent["name"], amount=ent["amount"]),
                )
                result = {
                    "requires_otp": True,
                    "transfer_initiated": True,
                    "transaction_token": init.transaction_token,
                    "otp_text": init.otp_text,
                    "otp_expires_in": init.otp_expires_in,
                    "recipient_user_id": init.recipient,
                    "recipient_email": init.recipient_email,
                    "amount": init.amount,
                    "message": "Transfer initiated. Verify spoken OTP via /api/v1/banking/transfer/verify-otp to complete the transaction.",
                }
            except HTTPException as exc:
                return VoiceCommandResponse(
                    success=False,
                    transcription=text,
                    detected_language=detected_lang,
                    intent=r["intent"],
                    confidence=r["confidence"],
                    entities=r["entities"],
                    result={"requires_otp": False, "transfer_initiated": False},
                    error=f"Transfer initiation failed: {exc.detail}",
                )

    elif r["intent"] == "GetLastTransactions":
        txns = await get_user_transactions(current_user["email"], limit=5)
        result = {"transactions": txns, "message": f"Last {len(txns)} transactions"}

    return VoiceCommandResponse(
        transcription=text,
        detected_language=detected_lang,
        intent=r["intent"],
        confidence=r["confidence"],
        entities=r["entities"],
        result=result,
    )

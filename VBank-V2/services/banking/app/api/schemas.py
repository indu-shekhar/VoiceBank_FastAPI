"""
Banking Service — Pydantic request / response models.
"""
from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel, EmailStr, Field


# ── User ────────────────────────────────────────────────────────────────────

class UserBase(BaseModel):
    email: EmailStr
    user_id: str = Field(..., min_length=3, max_length=50)


class UserProfile(UserBase):
    balance: float = Field(default=10000.0)
    voice_embedding_version: Optional[str] = None
    face_embedding_version: Optional[str] = None
    created_at: Optional[datetime] = None


# ── Auth ────────────────────────────────────────────────────────────────────

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user_id: str
    email: str


class AuthResult(BaseModel):
    success: bool
    voice_match: Optional[bool] = None
    voice_distance: Optional[float] = None
    face_match: Optional[bool] = None
    face_distance: Optional[float] = None
    error: Optional[str] = None


# ── OTP ─────────────────────────────────────────────────────────────────────

class OTPResponse(BaseModel):
    otp_text: str
    expires_in: int = 60


class OTPVerifyResponse(BaseModel):
    success: bool
    otp_match: bool = False
    voice_match: bool = False
    error: Optional[str] = None


# ── Transactions ────────────────────────────────────────────────────────────

class PendingTransferRequest(BaseModel):
    recipient_user_id: str
    amount: float = Field(..., gt=0)


class TransactionRecord(BaseModel):
    transaction_id: Optional[str] = None
    acc_email: str
    sent_to_email: Optional[str] = None
    transaction_type: str
    amount: float
    timestamp: Optional[datetime] = None


class TransactionHistoryResponse(BaseModel):
    transactions: List[TransactionRecord]
    count: int


class BalanceResponse(BaseModel):
    email: str
    user_id: str
    balance: float


class TransferResponse(BaseModel):
    success: bool
    message: str
    new_balance: Optional[float] = None
    transaction_id: Optional[str] = None
    error: Optional[str] = None


class TransferInitiateResponse(BaseModel):
    success: bool
    message: str
    transaction_token: Optional[str] = None
    otp_text: Optional[str] = None
    otp_expires_in: Optional[int] = None
    recipient: Optional[str] = None
    recipient_email: Optional[str] = None
    amount: Optional[float] = None
    error: Optional[str] = None


class TransferVerifyResponse(BaseModel):
    success: bool
    otp_match: bool = False
    voice_match: bool = False
    message: Optional[str] = None
    transaction_id: Optional[str] = None
    new_balance: Optional[float] = None
    recipient: Optional[str] = None
    amount: Optional[float] = None
    error: Optional[str] = None
    can_retry: bool = False


class VoiceCommandResponse(BaseModel):
    transcription: str
    detected_language: Optional[str] = None
    intent: str
    confidence: Optional[float] = None
    entities: Optional[dict] = None
    result: Optional[dict] = None
    success: bool = True
    error: Optional[str] = None


# ── Intent ──────────────────────────────────────────────────────────────────

class IntentRequest(BaseModel):
    text: str
    language: Optional[str] = None  # ISO 639-1 code e.g. "hi", "ta" — auto-detected if omitted


class IntentResponse(BaseModel):
    intent: str
    entities: Optional[dict] = None
    confidence: Optional[float] = None


# ── Health ──────────────────────────────────────────────────────────────────

class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    mongodb: str = "unknown"
    redis: str = "unknown"
    voice_auth: str = "unknown"
    face_auth: str = "unknown"

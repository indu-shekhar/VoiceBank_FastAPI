"""
Banking Service - Pydantic Models for Request/Response
"""
from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel, EmailStr, Field


# User Models
class UserBase(BaseModel):
    email: EmailStr
    user_id: str = Field(..., min_length=3, max_length=50)


class UserCreate(UserBase):
    """User registration - biometric data sent as files"""
    pass


class UserProfile(UserBase):
    balance: float = Field(default=10000.0)
    voice_embedding_version: Optional[str] = None
    face_embedding_version: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class UserInDB(UserProfile):
    """Full user document in MongoDB"""
    voice_embedding: Optional[str] = None  # Base64 encoded
    voice_embedding_shape: List[int] = [1, 192]
    face_embedding: Optional[str] = None  # Base64 encoded
    face_embedding_shape: List[int] = [128]


# Authentication Models
class LoginRequest(BaseModel):
    email: EmailStr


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


# OTP Models
class OTPResponse(BaseModel):
    otp_text: str  # Spoken version: "one two three four"
    expires_in: int = 60


class OTPVerifyRequest(BaseModel):
    spoken_text: str  # Transcribed speech from user


class OTPVerifyResponse(BaseModel):
    success: bool
    otp_match: bool = False
    voice_match: bool = False
    error: Optional[str] = None


# Transaction Models
class TransferRequest(BaseModel):
    recipient_user_id: str
    amount: float = Field(..., gt=0)


class SecureTransferRequest(BaseModel):
    """Transfer request with pending transaction token from OTP verification"""
    transaction_token: str = Field(..., description="Token received after OTP verification")


class PendingTransferRequest(BaseModel):
    """Initial transfer request to initiate OTP flow"""
    recipient_user_id: str
    amount: float = Field(..., gt=0)


class TransactionRecord(BaseModel):
    transaction_id: Optional[str] = None
    acc_email: str
    sent_to_email: Optional[str] = None
    transaction_type: str  # "Debit" or "Credit"
    amount: float
    timestamp: Optional[datetime] = None


class TransactionHistoryResponse(BaseModel):
    transactions: List[TransactionRecord]
    count: int


# Banking Operation Models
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


# Intent Classification Models
class IntentRequest(BaseModel):
    text: str


class IntentResponse(BaseModel):
    intent: str
    entities: Optional[dict] = None
    confidence: Optional[float] = None


# Health Check
class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    mongodb: str = "unknown"
    redis: str = "unknown"
    rabbitmq: str = "unknown"

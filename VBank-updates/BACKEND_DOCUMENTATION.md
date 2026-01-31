# VoiceBank Backend Documentation

> **Comprehensive Technical Documentation for VoiceBank Backend Services**
> 
> Version: 1.0.0  
> Last Updated: February 2026

---

## Table of Contents

1. [Architecture Overview](#1-architecture-overview)
2. [Services](#2-services)
   - [Banking Service](#21-banking-service)
   - [Voice Auth Service](#22-voice-auth-service)
   - [Face Auth Service](#23-face-auth-service)
3. [Infrastructure](#3-infrastructure)
   - [MongoDB](#31-mongodb)
   - [Redis](#32-redis)
   - [RabbitMQ](#33-rabbitmq)
4. [API Reference](#4-api-reference)
   - [Authentication Endpoints](#41-authentication-endpoints)
   - [Banking Endpoints](#42-banking-endpoints)
   - [Voice Auth Endpoints](#43-voice-auth-endpoints)
   - [Face Auth Endpoints](#44-face-auth-endpoints)
5. [Data Models](#5-data-models)
6. [Security Architecture](#6-security-architecture)
7. [Biometric Processing](#7-biometric-processing)
8. [Configuration](#8-configuration)
9. [Deployment & Operations](#9-deployment--operations)
10. [Error Handling](#10-error-handling)

---

## 1. Architecture Overview

### 1.1 System Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                              FRONTEND                                   │
│                    (HTML/CSS/JS Web Application)                        │
│                         Port: 5001 (Python HTTP Server)                 │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                         BANKING SERVICE                                  │
│                           Port: 8003                                     │
│   ┌─────────────────────────────────────────────────────────────────┐   │
│   │  • User Registration & Login                                     │   │
│   │  • Balance & Transaction Management                              │   │
│   │  • OTP Generation & Verification                                 │   │
│   │  • Voice Command Processing                                      │   │
│   │  • Intent Classification                                         │   │
│   │  • Biometric Orchestration                                       │   │
│   └─────────────────────────────────────────────────────────────────┘   │
└───────────────────┬───────────────────────────────┬─────────────────────┘
                    │                               │
          ┌─────────┴─────────┐           ┌─────────┴─────────┐
          ▼                   ▼           ▼                   ▼
┌─────────────────┐   ┌─────────────────┐ ┌─────────────────┐
│  VOICE AUTH     │   │  FACE AUTH      │ │   RABBITMQ      │
│  SERVICE        │   │  SERVICE        │ │   Message Queue │
│  Port: 8001     │   │  Port: 8002     │ │   Port: 5672    │
│                 │   │                 │ │                 │
│ • ECAPA-TDNN    │   │ • dlib ResNet   │ │ • Async Comms   │
│ • 192-dim emb   │   │ • 128-dim emb   │ │ • Job Queues    │
│ • Cosine dist   │   │ • Euclidean     │ │                 │
└────────┬────────┘   └────────┬────────┘ └─────────────────┘
         │                     │
         └──────────┬──────────┘
                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                           DATA LAYER                                     │
│  ┌─────────────────────┐         ┌─────────────────────────────────┐    │
│  │      MONGODB        │         │           REDIS                 │    │
│  │    Port: 27017      │         │        Port: 6379               │    │
│  │                     │         │                                 │    │
│  │ • Users Collection  │         │ • Session Management            │    │
│  │ • Transactions      │         │ • OTP Storage (TTL: 60s)        │    │
│  │ • Biometric Embeddings        │ • User Profile Cache            │    │
│  └─────────────────────┘         │ • Pending Transactions          │    │
│                                  └─────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────────────────┘
```

### 1.2 Technology Stack

| Component | Technology | Version | Purpose |
|-----------|------------|---------|---------|
| API Framework | FastAPI | ≥0.109.0 | REST API with async support |
| Voice Embeddings | SpeechBrain ECAPA-TDNN | ≥1.0.0 | 192-dim speaker embeddings |
| Face Embeddings | dlib + face_recognition | ≥19.24.0 | 128-dim face encodings |
| Database | MongoDB | 7.0+ | User & transaction storage |
| Cache | Redis | 7.0+ | Sessions, OTP, caching |
| Message Queue | RabbitMQ | 3.12+ | Async biometric processing |
| Speech-to-Text | Google Speech Recognition | — | OTP transcription |
| ML Intent | scikit-learn | ≥1.3.0 | Intent classification |
| Authentication | JWT (python-jose) | — | Stateless auth tokens |

### 1.3 Communication Patterns

1. **Synchronous (HTTP)**: Frontend ↔ Banking Service
2. **Asynchronous (RabbitMQ)**: Banking Service ↔ Biometric Services
3. **HTTP Fallback**: Direct HTTP calls when RabbitMQ unavailable

---

## 2. Services

### 2.1 Banking Service

**Port:** 8003  
**Conda Environment:** `voicebank-banking-service`  
**Base URL:** `http://localhost:8003`  
**API Documentation:** `http://localhost:8003/docs`

#### Purpose
The main orchestration service handling:
- User registration and authentication
- Banking operations (balance, transfers, transactions)
- OTP generation and verification
- Voice command processing
- Communication with biometric services

#### Directory Structure
```
banking-service/
├── main.py                 # FastAPI application entry point
├── requirements.txt        # Python dependencies
└── app/
    ├── __init__.py
    ├── auth.py             # JWT authentication utilities
    ├── config.py           # Service configuration (Settings)
    ├── database.py         # MongoDB connection and collections
    ├── intent.py           # Intent classification (TF-IDF + LogisticRegression)
    ├── message_queue.py    # RabbitMQ client for biometric services
    ├── models.py           # Pydantic request/response models
    ├── otp.py              # OTP generation and verification
    ├── redis_client.py     # Redis connection and utilities
    ├── repository.py       # Data access layer (MongoDB operations)
    └── routes/
        ├── __init__.py
        ├── auth_routes.py      # /api/v1/auth/* endpoints
        └── banking_routes.py   # /api/v1/banking/* endpoints
```

#### Key Responsibilities

| Responsibility | Description |
|----------------|-------------|
| User Management | Registration, profile storage, biometric enrollment |
| Authentication | JWT token generation/validation, session management |
| Balance Operations | Account balance queries and updates |
| Transfers | Secure transfer flow with OTP + voice verification |
| Transaction History | Recording and querying transaction records |
| OTP System | 4-digit spoken OTP generation, STT, verification |
| Intent Processing | Voice command → intent classification → action |
| Biometric Orchestration | Coordinate voice/face verification via RabbitMQ |

---

### 2.2 Voice Auth Service

**Port:** 8001  
**Conda Environment:** `voicebank-voice-auth-service`  
**Base URL:** `http://localhost:8001`  
**API Documentation:** `http://localhost:8001/docs`

#### Purpose
Microservice dedicated to speaker embedding extraction and voice verification.

#### Technology
- **Model:** SpeechBrain ECAPA-TDNN (spkrec-ecapa-voxceleb)
- **Embedding Dimension:** 192
- **Distance Metric:** Cosine distance
- **Sample Rate:** 16kHz mono

#### Directory Structure
```
voice-auth-service/
├── main.py                 # FastAPI application entry point
├── requirements.txt        # Python dependencies
└── app/
    ├── __init__.py
    ├── config.py           # Service configuration
    ├── message_queue.py    # RabbitMQ consumer
    ├── routes.py           # HTTP endpoints
    └── voice_processor.py  # Core embedding & verification logic
```

#### Embedding Extraction Pipeline
```
Audio Input → Format Detection → Convert to 16kHz WAV → Load with soundfile
    → Resample if needed → Tensor Conversion → ECAPA-TDNN Model
    → 192-dimensional embedding (numpy array)
```

#### Verification Process
```python
# Cosine distance calculation
distance = 1 - cosine_similarity(embedding1, embedding2)

# Match determination
is_match = distance < threshold  # Default threshold: 0.8
```

#### Threshold Values
| Scenario | Threshold | Notes |
|----------|-----------|-------|
| Standard Login | 0.75 | Stricter for security |
| OTP Verification | 0.85 | Relaxed for short audio |

---

### 2.3 Face Auth Service

**Port:** 8002  
**Conda Environment:** `voicebank-face-auth-service`  
**Base URL:** `http://localhost:8002`  
**API Documentation:** `http://localhost:8002/docs`

#### Purpose
Microservice for face embedding extraction and face verification.

#### Technology
- **Library:** face_recognition (dlib ResNet)
- **Embedding Dimension:** 128
- **Distance Metric:** Euclidean distance
- **Detection:** HOG-based face detection

#### Directory Structure
```
face-auth-service/
├── main.py                 # FastAPI application entry point
├── requirements.txt        # Python dependencies
└── app/
    ├── __init__.py
    ├── config.py           # Service configuration
    ├── face_processor.py   # Core embedding & verification logic
    ├── message_queue.py    # RabbitMQ consumer
    └── routes.py           # HTTP endpoints
```

#### Embedding Extraction Pipeline
```
Image Input → Load Image → Detect Faces → Extract First Face
    → dlib ResNet Encoding → 128-dimensional embedding
```

#### Verification Process
```python
# Euclidean distance calculation
distance = np.linalg.norm(encoding1 - encoding2)

# Match determination using face_recognition
is_match = face_recognition.compare_faces([encoding1], encoding2, tolerance=0.6)
```

#### Tolerance Value
| Scenario | Tolerance | Notes |
|----------|-----------|-------|
| Standard | 0.6 | face_recognition default |

---

## 3. Infrastructure

### 3.1 MongoDB

**Port:** 27017  
**Database:** `voicebank`  
**Data Directory:** `services/data/mongodb`

#### Collections

##### `users` Collection
```javascript
{
  "_id": ObjectId,
  "email": "user@example.com",          // Unique, indexed
  "user_id": "john_doe",                 // Unique, indexed
  "balance": 10000.0,                    // USD
  "voice_embedding": "base64...",        // Base64-encoded 192-dim array
  "voice_embedding_shape": [1, 192],
  "voice_embedding_version": "v1.0.0-ecapa-voxceleb",
  "face_embedding": "base64...",         // Base64-encoded 128-dim array
  "face_embedding_shape": [128],
  "face_embedding_version": "v1.0.0-dlib-resnet",
  "created_at": ISODate,
  "updated_at": ISODate
}
```

##### `transactions` Collection
```javascript
{
  "_id": ObjectId,
  "acc_email": "sender@example.com",     // Indexed
  "sent_to_email": "recipient@example.com",
  "transaction_type": "Debit",           // "Debit" or "Credit"
  "amount": 100.0,
  "timestamp": ISODate                   // Indexed
}
```

#### Indexes
```javascript
// Users collection
{ "email": 1 }        // Unique
{ "user_id": 1 }      // Unique

// Transactions collection
{ "acc_email": 1 }
{ "timestamp": 1 }
```

---

### 3.2 Redis

**Port:** 6379  
**Database:** 0

#### Key Patterns

| Pattern | TTL | Description |
|---------|-----|-------------|
| `session:{jti}` | 24h | User session data |
| `otp:{email}` | 60s | OTP data for verification |
| `user:{email}` | 24h | Cached user profile |
| `pending_tx:{token}` | 5m | Pending transfer data |
| `pending_transfer:{email}` | 5m | Pending transfer by user |

#### Data Structures

##### Session Data
```json
{
  "email": "user@example.com",
  "user_id": "john_doe",
  "balance": 10000.0,
  "created_at": "2026-02-01T10:00:00Z",
  "verified_at": "2026-02-01T10:00:00Z"
}
```

##### OTP Data
```json
{
  "otp_digits": "5271",
  "otp_text": "five two seven one",
  "created_at": 1706789400.123
}
```

##### Pending Transaction
```json
{
  "sender_email": "sender@example.com",
  "recipient_user_id": "john_doe",
  "recipient_email": "recipient@example.com",
  "amount": 100.0,
  "status": "pending_otp",
  "otp_verified": false,
  "voice_verified": false
}
```

---

### 3.3 RabbitMQ

**Port:** 5672 (AMQP), 15672 (Management UI)  
**Credentials:** guest/guest  
**Data Directory:** `services/data/rabbitmq`

#### Exchange
- **Name:** `biometric.direct`
- **Type:** Direct
- **Durable:** Yes

#### Queues

| Queue Name | Purpose | Producer | Consumer |
|------------|---------|----------|----------|
| `voice.extract` | Voice embedding extraction requests | Banking | Voice Auth |
| `voice.verify` | Voice verification requests | Banking | Voice Auth |
| `voice.result` | Voice operation results | Voice Auth | Banking |
| `face.extract` | Face embedding extraction requests | Banking | Face Auth |
| `face.verify` | Face verification requests | Banking | Face Auth |
| `face.result` | Face operation results | Face Auth | Banking |

#### Message Format

##### Extraction Request
```json
{
  "correlation_id": "uuid",
  "audio_data": "base64-encoded-bytes"   // or "image_data" for face
}
```

##### Verification Request
```json
{
  "correlation_id": "uuid",
  "embedding1_data": "base64-encoded-embedding",
  "embedding1_shape": [1, 192],
  "audio2_data": "base64-encoded-audio",  // or embedding2_data
  "threshold": 0.8
}
```

##### Result Message
```json
{
  "correlation_id": "uuid",
  "success": true,
  "embedding": "base64-encoded",
  "embedding_shape": [1, 192],
  "embedding_version": "v1.0.0-ecapa-voxceleb",
  "is_match": true,              // for verify operations
  "distance": 0.45               // for verify operations
}
```

---

## 4. API Reference

### 4.1 Authentication Endpoints

Base URL: `http://localhost:8003/api/v1/auth`

---

#### POST `/register`

**Summary:** Register new user with biometric enrollment

**Request:** `multipart/form-data`

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `email` | string | Yes | Unique email address |
| `user_id` | string | Yes | Unique user ID (3-50 chars) |
| `audio` | file | Yes | Voice sample (3-10 seconds) |
| `face_image` | file | Yes | Front-facing face photo |

**Response:** `200 OK`
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5...",
  "token_type": "bearer",
  "expires_in": 86400,
  "user_id": "john_doe",
  "email": "john@example.com"
}
```

**Errors:**
- `400`: User exists / Empty files / Embedding extraction failed
- `503`: Biometric service unavailable
- `504`: Biometric service timeout

---

#### POST `/login`

**Summary:** Authenticate with voice and face biometrics

**Request:** `multipart/form-data`

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `email` | string | Yes | Registered email |
| `audio` | file | Yes | Voice sample |
| `face_image` | file | Yes | Face photo |

**Response:** `200 OK`
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5...",
  "token_type": "bearer",
  "expires_in": 86400,
  "user_id": "john_doe",
  "email": "john@example.com"
}
```

**Errors:**
- `404`: User not found
- `401`: Voice/Face verification failed
- `503`: Biometric service unavailable
- `504`: Biometric service timeout

---

#### POST `/verify-biometrics`

**Summary:** Verify biometrics without creating session (testing/step-up auth)

**Request:** `multipart/form-data`

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `email` | string | Yes | User's email |
| `audio` | file | No | Voice sample to verify |
| `face_image` | file | No | Face photo to verify |

**Response:** `200 OK`
```json
{
  "success": true,
  "voice_match": true,
  "voice_distance": 0.45,
  "face_match": true,
  "face_distance": 0.32,
  "error": null
}
```

---

### 4.2 Banking Endpoints

Base URL: `http://localhost:8003/api/v1/banking`  
**Authentication:** Bearer token required (except where noted)

---

#### GET `/balance`

**Summary:** Get current account balance

**Headers:**
```
Authorization: Bearer <token>
```

**Response:** `200 OK`
```json
{
  "email": "john@example.com",
  "user_id": "john_doe",
  "balance": 10000.0
}
```

---

#### POST `/transfer/initiate`

**Summary:** Step 1 - Initiate secure transfer with OTP

**Headers:**
```
Authorization: Bearer <token>
Content-Type: application/json
```

**Request Body:**
```json
{
  "recipient_user_id": "jane_doe",  // or email, case-insensitive
  "amount": 100.0
}
```

**Response:** `200 OK`
```json
{
  "success": true,
  "message": "Transfer initiated. Please verify with OTP.",
  "transaction_token": "uuid",
  "otp_text": "five two seven one",
  "otp_expires_in": 60,
  "recipient": "jane_doe",
  "recipient_email": "jane@example.com",
  "amount": 100.0
}
```

**Errors:**
- `400`: Insufficient balance / Cannot transfer to self
- `404`: Recipient not found

---

#### POST `/transfer/verify-otp`

**Summary:** Step 2 - Verify OTP with voice and execute transfer

**Headers:**
```
Authorization: Bearer <token>
```

**Request:** `multipart/form-data`

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `audio` | file | Yes | Audio of user speaking OTP |
| `transaction_token` | string | Yes | Token from initiate step |

**Response (Success):** `200 OK`
```json
{
  "success": true,
  "otp_match": true,
  "voice_match": true,
  "message": "Transfer completed successfully",
  "transaction_id": "objectid",
  "new_balance": 9900.0,
  "recipient": "jane_doe",
  "amount": 100.0
}
```

**Response (Failure):**
```json
{
  "success": false,
  "otp_match": true,
  "voice_match": false,
  "error": "Voice mismatch (distance: 0.92)",
  "can_retry": true
}
```

---

#### POST `/transfer/regenerate-otp`

**Summary:** Generate new OTP for existing pending transfer

**Headers:**
```
Authorization: Bearer <token>
```

**Response:** `200 OK`
```json
{
  "success": true,
  "otp_text": "three seven two nine",
  "expires_in": 60,
  "message": "New OTP generated. Please speak the OTP for verification.",
  "pending_transfer": {
    "recipient": "jane_doe",
    "amount": 100.0
  }
}
```

---

#### DELETE `/transfer/cancel`

**Summary:** Cancel pending transfer

**Headers:**
```
Authorization: Bearer <token>
```

**Response:** `200 OK`
```json
{
  "success": true,
  "message": "Pending transfer cancelled successfully"
}
```

---

#### GET `/transactions`

**Summary:** Get transaction history

**Headers:**
```
Authorization: Bearer <token>
```

**Query Parameters:**
- `limit` (int, default: 10, max: 100)
- `skip` (int, default: 0)

**Response:** `200 OK`
```json
{
  "transactions": [
    {
      "transaction_id": "objectid",
      "acc_email": "john@example.com",
      "sent_to_email": "jane@example.com",
      "transaction_type": "Debit",
      "amount": 100.0,
      "timestamp": "2026-02-01T10:00:00Z"
    }
  ],
  "count": 15
}
```

---

#### GET `/otp/generate`

**Summary:** Generate OTP for standalone verification

**Response:** `200 OK`
```json
{
  "otp_text": "five two seven one",
  "expires_in": 60
}
```

---

#### POST `/otp/verify`

**Summary:** Verify OTP with voice authentication

**Request:** `multipart/form-data`

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `audio` | file | Yes | Audio of user speaking OTP |

**Response:** `200 OK`
```json
{
  "success": true,
  "otp_match": true,
  "voice_match": true,
  "error": null
}
```

---

#### POST `/intent`

**Summary:** Classify banking intent from text

**Request Body:**
```json
{
  "text": "transfer 100 to john_doe"
}
```

**Response:** `200 OK`
```json
{
  "intent": "TransferMoney",
  "entities": {
    "name": "John_doe",
    "amount": 100.0
  },
  "confidence": 0.95
}
```

---

#### POST `/voice-command`

**Summary:** Process voice command end-to-end

**Request:** `multipart/form-data`

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `audio` | file | Yes | Voice command audio |

**Response:** `200 OK`
```json
{
  "transcription": "check my balance",
  "intent": "CheckBalance",
  "confidence": 0.98,
  "entities": null,
  "result": {
    "balance": 10000.0,
    "message": "Your current balance is $10,000.00"
  }
}
```

**For transfer commands:**
```json
{
  "transcription": "transfer 100 to jane",
  "intent": "TransferMoney",
  "confidence": 0.92,
  "entities": {
    "name": "Jane",
    "amount": 100.0
  },
  "result": {
    "success": false,
    "requires_otp": true,
    "recipient_user_id": "jane_doe",
    "recipient_email": "jane@example.com",
    "amount": 100.0,
    "message": "To transfer $100.00 to jane_doe, please complete OTP verification"
  }
}
```

---

### 4.3 Voice Auth Endpoints

Base URL: `http://localhost:8001/api/v1`

---

#### GET `/health`

**Response:**
```json
{
  "status": "healthy",
  "service": "voice-auth-service",
  "version": "1.0.0",
  "embedding_model": "speechbrain/spkrec-ecapa-voxceleb"
}
```

---

#### POST `/extract-embedding`

**Request:** `multipart/form-data`

| Field | Type | Description |
|-------|------|-------------|
| `audio` | file | Audio file to process |

**Response:**
```json
{
  "success": true,
  "embedding": "base64-encoded-embedding",
  "embedding_shape": [1, 192],
  "embedding_version": "v1.0.0-ecapa-voxceleb",
  "error": null
}
```

---

#### POST `/verify`

**Request Body:**
```json
{
  "embedding1": "base64-encoded",
  "embedding1_shape": [1, 192],
  "embedding2": "base64-encoded",
  "embedding2_shape": [1, 192],
  "threshold": 0.8
}
```

**Response:**
```json
{
  "success": true,
  "is_match": true,
  "distance": 0.45,
  "threshold": 0.8,
  "error": null
}
```

---

#### POST `/verify-audio`

**Request:** `multipart/form-data`

| Field | Type | Description |
|-------|------|-------------|
| `audio1` | file | Enrolled audio |
| `audio2` | file | Test audio |
| `threshold` | float | Verification threshold (default: 0.8) |

**Response:**
```json
{
  "success": true,
  "is_match": true,
  "distance": 0.52,
  "threshold": 0.8,
  "error": null
}
```

---

### 4.4 Face Auth Endpoints

Base URL: `http://localhost:8002/api/v1`

---

#### GET `/health`

**Response:**
```json
{
  "status": "healthy",
  "service": "face-auth-service",
  "version": "1.0.0"
}
```

---

#### POST `/extract-embedding`

**Request:** `multipart/form-data`

| Field | Type | Description |
|-------|------|-------------|
| `image` | file | Face image to process |

**Response:**
```json
{
  "success": true,
  "embedding": "base64-encoded-embedding",
  "embedding_shape": [128],
  "embedding_version": "v1.0.0-dlib-resnet",
  "error": null
}
```

---

#### POST `/verify`

**Request Body:**
```json
{
  "embedding1": "base64-encoded",
  "embedding1_shape": [128],
  "embedding2": "base64-encoded",
  "embedding2_shape": [128],
  "tolerance": 0.6
}
```

**Response:**
```json
{
  "success": true,
  "is_match": true,
  "distance": 0.32,
  "tolerance": 0.6,
  "error": null
}
```

---

#### POST `/detect`

**Request:** `multipart/form-data`

| Field | Type | Description |
|-------|------|-------------|
| `image` | file | Image for face detection |

**Response:**
```json
{
  "success": true,
  "faces": [
    {"top": 50, "right": 200, "bottom": 250, "left": 50}
  ],
  "count": 1,
  "error": null
}
```

---

## 5. Data Models

### 5.1 Pydantic Models (Banking Service)

#### User Models
```python
class UserBase(BaseModel):
    email: EmailStr
    user_id: str = Field(..., min_length=3, max_length=50)

class UserProfile(UserBase):
    balance: float = Field(default=10000.0)
    voice_embedding_version: Optional[str] = None
    face_embedding_version: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

class UserInDB(UserProfile):
    voice_embedding: Optional[str] = None  # Base64 encoded
    voice_embedding_shape: List[int] = [1, 192]
    face_embedding: Optional[str] = None  # Base64 encoded
    face_embedding_shape: List[int] = [128]
```

#### Authentication Models
```python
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
```

#### OTP Models
```python
class OTPResponse(BaseModel):
    otp_text: str  # "one two three four"
    expires_in: int = 60

class OTPVerifyResponse(BaseModel):
    success: bool
    otp_match: bool = False
    voice_match: bool = False
    error: Optional[str] = None
```

#### Transaction Models
```python
class TransferRequest(BaseModel):
    recipient_user_id: str
    amount: float = Field(..., gt=0)

class PendingTransferRequest(BaseModel):
    recipient_user_id: str
    amount: float = Field(..., gt=0)

class TransactionRecord(BaseModel):
    transaction_id: Optional[str] = None
    acc_email: str
    sent_to_email: Optional[str] = None
    transaction_type: str  # "Debit" or "Credit"
    amount: float
    timestamp: Optional[datetime] = None

class TransferResponse(BaseModel):
    success: bool
    message: str
    new_balance: Optional[float] = None
    transaction_id: Optional[str] = None
    error: Optional[str] = None
```

#### Intent Models
```python
class IntentRequest(BaseModel):
    text: str

class IntentResponse(BaseModel):
    intent: str
    entities: Optional[dict] = None
    confidence: Optional[float] = None
```

---

## 6. Security Architecture

### 6.1 Authentication Flow

```
┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│   Frontend   │────▶│   Banking    │────▶│  Biometric   │
│              │     │   Service    │     │   Services   │
└──────────────┘     └──────────────┘     └──────────────┘
       │                    │                    │
       │  1. POST /login    │                    │
       │  (audio + image)   │                    │
       │───────────────────▶│                    │
       │                    │  2. Verify voice   │
       │                    │  (RabbitMQ)        │
       │                    │───────────────────▶│
       │                    │◀───────────────────│
       │                    │  3. Verify face    │
       │                    │  (RabbitMQ)        │
       │                    │───────────────────▶│
       │                    │◀───────────────────│
       │                    │                    │
       │  4. JWT Token      │                    │
       │◀───────────────────│                    │
       │                    │                    │
```

### 6.2 JWT Token Structure

```javascript
{
  "sub": "user@example.com",     // Subject (email)
  "user_id": "john_doe",         // User identifier
  "jti": "uuid",                 // JWT ID (for session tracking)
  "exp": 1706875400,             // Expiration timestamp
  "iat": 1706789000              // Issued at timestamp
}
```

**Configuration:**
- Algorithm: HS256
- Expiration: 24 hours (1440 minutes)
- Secret Key: Configurable via `JWT_SECRET_KEY`

### 6.3 Secure Transfer Flow (Replay Attack Prevention)

The system implements a 2-step transfer verification to prevent replay attacks:

```
┌─────────────────────────────────────────────────────────────┐
│                  SECURE TRANSFER FLOW                        │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  Step 1: Initiate (/transfer/initiate)                      │
│  ─────────────────────────────────────                      │
│  • Validate recipient exists (case-insensitive)             │
│  • Check sender has sufficient balance                      │
│  • Generate fresh 4-digit OTP                               │
│  • Store pending transaction (5min TTL)                     │
│  • Return transaction_token + otp_text                      │
│                                                              │
│  Step 2: Verify (/transfer/verify-otp)                      │
│  ────────────────────────────────────                       │
│  • Transcribe audio (Speech-to-Text)                        │
│  • Verify OTP text matches (85% fuzzy match)                │
│  • Extract voice embedding from audio                       │
│  • Compare with enrolled voice (cosine distance)            │
│  • If BOTH pass: Execute transfer, clean up                 │
│  • If OTP fails: Allow retry (can_retry: true)              │
│  • If voice fails: Allow retry with new OTP                 │
│                                                              │
│  Why This Prevents Replay Attacks:                          │
│  ─────────────────────────────────                          │
│  • OTP is time-limited (60 seconds)                         │
│  • OTP is single-use (deleted after success)                │
│  • Voice biometric verifies the speaker                     │
│  • Recording old audio won't work with new OTP              │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

### 6.4 OTP Verification Details

**OTP Format:**
- 4 digits (configurable)
- Spoken format: "five two seven one"
- Stored in Redis with 60-second TTL

**Matching Logic:**
```python
# Text similarity (fuzzy matching)
text_similarity = SequenceMatcher(None, expected_text, spoken_text).ratio()

# Digit similarity (after extraction)
digit_similarity = SequenceMatcher(None, expected_digits, spoken_digits).ratio()

# Use best match
best_similarity = max(text_similarity, digit_similarity)

# Threshold: 85% similarity
is_match = best_similarity >= 0.85
```

### 6.5 Biometric Thresholds

| Verification Type | Metric | Threshold | Notes |
|-------------------|--------|-----------|-------|
| Voice (Login) | Cosine distance | 0.75 | Stricter for initial auth |
| Voice (OTP) | Cosine distance | 0.85 | Relaxed for short audio |
| Face | Euclidean distance | 0.6 | dlib default |

**Distance Interpretation:**
- **Cosine distance:** 0 = identical, 2 = opposite (lower = more similar)
- **Euclidean distance:** 0 = identical, unbounded (lower = more similar)

---

## 7. Biometric Processing

### 7.1 Voice Embedding Pipeline

```
┌─────────────┐    ┌─────────────┐    ┌─────────────┐    ┌─────────────┐
│  Raw Audio  │───▶│   Convert   │───▶│   Load &    │───▶│   ECAPA-    │
│  (any fmt)  │    │  to 16kHz   │    │  Normalize  │    │   TDNN      │
└─────────────┘    │  mono WAV   │    │             │    └──────┬──────┘
                   └─────────────┘    └─────────────┘           │
                                                                ▼
                                                      ┌─────────────┐
                                                      │  192-dim    │
                                                      │  Embedding  │
                                                      └─────────────┘
```

**Model:** speechbrain/spkrec-ecapa-voxceleb
- Pre-trained on VoxCeleb dataset
- ECAPA-TDNN (Emphasized Channel Attention, Propagation and Aggregation)
- Produces 192-dimensional speaker embeddings

**Audio Requirements:**
- Sample rate: 16kHz (resampled automatically)
- Channels: Mono (converted automatically)
- Duration: 2-10 seconds recommended
- Format: WAV, WebM, MP3, etc. (converted via pydub)

### 7.2 Face Embedding Pipeline

```
┌─────────────┐    ┌─────────────┐    ┌─────────────┐    ┌─────────────┐
│  Raw Image  │───▶│   Load      │───▶│   Detect    │───▶│   dlib      │
│  (any fmt)  │    │  Image      │    │   Faces     │    │   ResNet    │
└─────────────┘    └─────────────┘    └─────────────┘    └──────┬──────┘
                                                                │
                                                                ▼
                                                      ┌─────────────┐
                                                      │  128-dim    │
                                                      │  Encoding   │
                                                      └─────────────┘
```

**Library:** face_recognition (dlib wrapper)
- Uses dlib's ResNet-based face recognition model
- Pre-trained on ~3 million faces
- Produces 128-dimensional face encodings

**Image Requirements:**
- Single face in frame (uses first detected face if multiple)
- Good lighting on face
- Front-facing preferred
- Format: JPEG, PNG, BMP, etc.

### 7.3 Intent Classification

**Algorithm:** TF-IDF + Logistic Regression

**Training Data:**
```python
TRAINING_DATA = {
    "CheckBalance": [
        "what is my balance",
        "check my balance",
        "show balance",
        # ... more examples
    ],
    "TransferMoney": [
        "transfer money",
        "send 100 to john",
        "pay 500 to alice",
        # ... more examples
    ],
    "GetLastTransactions": [
        "show transactions",
        "transaction history",
        "recent activity",
        # ... more examples
    ]
}
```

**Vectorizer Configuration:**
- TF-IDF with unigrams and bigrams
- Max features: 1000
- Lowercase: True

**Entity Extraction (for TransferMoney):**
```python
# Regex patterns
patterns = [
    r"(?:transfer|send|pay)\s*(?:\$)?(\d+(?:\.\d{2})?)\s*(?:dollars?)?\s*to\s+(\w+)",
    r"(?:transfer|send|pay)\s+(\w+)\s*(?:\$)?(\d+(?:\.\d{2})?)",
    r"(\d+(?:\.\d{2})?)\s*(?:dollars?)?\s*to\s+(\w+)",
]
```

---

## 8. Configuration

### 8.1 Banking Service Settings

```python
class Settings(BaseSettings):
    # Service Configuration
    SERVICE_NAME: str = "banking-service"
    SERVICE_HOST: str = "0.0.0.0"
    SERVICE_PORT: int = 8003
    DEBUG: bool = False
    
    # MongoDB Configuration
    MONGODB_URL: str = "mongodb://localhost:27017"
    MONGODB_DATABASE: str = "voicebank"
    
    # Redis Configuration
    REDIS_URL: str = "redis://localhost:6379"
    REDIS_DB: int = 0
    
    # JWT Configuration
    JWT_SECRET_KEY: str = "your-super-secret-jwt-key-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24 hours
    
    # OTP Configuration
    OTP_LENGTH: int = 4
    OTP_EXPIRY_SECONDS: int = 60
    
    # Biometric Service URLs (HTTP fallback)
    VOICE_AUTH_SERVICE_URL: str = "http://localhost:8001"
    FACE_AUTH_SERVICE_URL: str = "http://localhost:8002"
    
    # RabbitMQ Configuration
    RABBITMQ_HOST: str = "localhost"
    RABBITMQ_PORT: int = 5672
    RABBITMQ_USER: str = "guest"
    RABBITMQ_PASSWORD: str = "guest"
    RABBITMQ_VHOST: str = "/"
    
    # Queue Names
    QUEUE_VOICE_EXTRACT: str = "voice.extract"
    QUEUE_VOICE_VERIFY: str = "voice.verify"
    QUEUE_VOICE_RESULT: str = "voice.result"
    QUEUE_FACE_EXTRACT: str = "face.extract"
    QUEUE_FACE_VERIFY: str = "face.verify"
    QUEUE_FACE_RESULT: str = "face.result"
    
    # Exchange Configuration
    EXCHANGE_BIOMETRIC: str = "biometric.direct"
    
    # Verification Thresholds
    VOICE_VERIFY_THRESHOLD: float = 0.8
    VOICE_VERIFY_THRESHOLD_OTP: float = 0.85
    FACE_VERIFY_TOLERANCE: float = 0.6
    
    # Banking Defaults
    DEFAULT_BALANCE: float = 10000.0
    
    # Session Configuration
    SESSION_CACHE_TTL: int = 86400  # 24 hours
```

### 8.2 Voice Auth Service Settings

```python
class Settings(BaseSettings):
    SERVICE_NAME: str = "voice-auth-service"
    SERVICE_HOST: str = "0.0.0.0"
    SERVICE_PORT: int = 8001
    DEBUG: bool = False
    
    # Voice Embedding Model
    EMBEDDING_MODEL: str = "speechbrain/spkrec-ecapa-voxceleb"
    EMBEDDING_VERSION: str = "v1.0.0-ecapa-voxceleb"
    EMBEDDING_DIMENSION: int = 192
    
    # Verification Thresholds
    VOICE_VERIFY_THRESHOLD: float = 0.8
    VOICE_VERIFY_THRESHOLD_RELAXED: float = 0.85
    
    # Audio Processing
    SAMPLE_RATE: int = 16000
    TEMP_AUDIO_DIR: str = "/tmp/voice-auth"
    
    # RabbitMQ Configuration
    RABBITMQ_HOST: str = "localhost"
    RABBITMQ_PORT: int = 5672
    RABBITMQ_USER: str = "guest"
    RABBITMQ_PASSWORD: str = "guest"
    RABBITMQ_VHOST: str = "/"
    
    # Queue Names
    QUEUE_VOICE_EXTRACT: str = "voice.extract"
    QUEUE_VOICE_VERIFY: str = "voice.verify"
    QUEUE_VOICE_RESULT: str = "voice.result"
    EXCHANGE_BIOMETRIC: str = "biometric.direct"
```

### 8.3 Face Auth Service Settings

```python
class Settings(BaseSettings):
    SERVICE_NAME: str = "face-auth-service"
    SERVICE_HOST: str = "0.0.0.0"
    SERVICE_PORT: int = 8002
    DEBUG: bool = False
    
    # Face Embedding Configuration
    EMBEDDING_VERSION: str = "v1.0.0-dlib-resnet"
    EMBEDDING_DIMENSION: int = 128
    
    # Face Verification Settings
    FACE_TOLERANCE: float = 0.6
    
    # Temp File Storage
    TEMP_FACE_DIR: str = "/tmp/face-auth"
    
    # RabbitMQ Configuration
    RABBITMQ_HOST: str = "localhost"
    RABBITMQ_PORT: int = 5672
    RABBITMQ_USER: str = "guest"
    RABBITMQ_PASSWORD: str = "guest"
    RABBITMQ_VHOST: str = "/"
    
    # Queue Names
    QUEUE_FACE_EXTRACT: str = "face.extract"
    QUEUE_FACE_VERIFY: str = "face.verify"
    QUEUE_FACE_RESULT: str = "face.result"
    EXCHANGE_BIOMETRIC: str = "biometric.direct"
```

### 8.4 Environment Variables

All settings can be overridden via environment variables or `.env` file:

```bash
# .env file example
JWT_SECRET_KEY=your-production-secret-key
MONGODB_URL=mongodb://production-server:27017
REDIS_URL=redis://production-redis:6379
RABBITMQ_HOST=production-rabbitmq
DEBUG=false
```

---

## 9. Deployment & Operations

### 9.1 Directory Structure

```
VBank-updates/
├── README.md
├── BACKEND_DOCUMENTATION.md
├── frontend/
│   ├── app.js
│   ├── index.html
│   ├── styles.css
│   └── server.py
└── services/
    ├── banking-service/
    │   ├── main.py
    │   ├── requirements.txt
    │   └── app/
    ├── voice-auth-service/
    │   ├── main.py
    │   ├── requirements.txt
    │   └── app/
    ├── face-auth-service/
    │   ├── main.py
    │   ├── requirements.txt
    │   └── app/
    ├── data/
    │   ├── mongodb/
    │   └── rabbitmq/
    ├── logs/
    │   ├── banking-service.log
    │   ├── voice-auth-service.log
    │   └── face-auth-service.log
    └── scripts/
        ├── start-all.sh
        ├── stop-all.sh
        ├── restart-all.sh
        ├── start-infra.sh
        ├── stop-infra.sh
        ├── setup-conda-envs.sh
        ├── status.sh
        └── logs.sh
```

### 9.2 Conda Environments

Three separate conda environments are used:

```bash
# Create environments
./scripts/setup-conda-envs.sh

# Environments created:
# - voicebank-banking-service (Python 3.11)
# - voicebank-voice-auth-service (Python 3.11)
# - voicebank-face-auth-service (Python 3.11)
```

**Why Separate Environments?**
- Voice service requires PyTorch + SpeechBrain (heavy)
- Face service requires dlib + face_recognition
- Banking service has minimal ML dependencies
- Avoids dependency conflicts

### 9.3 Startup Commands

```bash
# Navigate to scripts directory
cd VBank-updates/services/scripts

# Start infrastructure (MongoDB, Redis, RabbitMQ)
./start-infra.sh

# Start all microservices
./start-all.sh

# Start frontend (in another terminal)
cd ../frontend
python server.py
# → Frontend available at http://localhost:5001

# Check status
./status.sh

# View logs
./logs.sh
# or
tail -f ../logs/banking-service.log
```

### 9.4 Service URLs

| Service | URL | Purpose |
|---------|-----|---------|
| Frontend | http://localhost:5001 | Web application |
| Banking API | http://localhost:8003 | Main API |
| Banking Docs | http://localhost:8003/docs | Swagger UI |
| Voice Auth API | http://localhost:8001 | Voice service |
| Voice Auth Docs | http://localhost:8001/docs | Swagger UI |
| Face Auth API | http://localhost:8002 | Face service |
| Face Auth Docs | http://localhost:8002/docs | Swagger UI |
| RabbitMQ Management | http://localhost:15672 | Queue monitoring |

### 9.5 Log Files

```
services/logs/
├── banking-service.log     # Banking service logs
├── voice-auth-service.log  # Voice auth logs
├── face-auth-service.log   # Face auth logs
├── mongodb.log             # MongoDB logs
├── redis.log               # Redis logs
└── rabbitmq.log            # RabbitMQ logs
```

**Log Format (Loguru):**
```
2026-02-01 10:00:00.123 | INFO     | app.routes.auth_routes:register:45 - User registered: john@example.com
2026-02-01 10:00:05.456 | DEBUG    | app.voice_processor:verify_voice:180 - Voice verification: distance=0.45, threshold=0.8, match=True
```

### 9.6 Health Checks

```bash
# Banking service
curl http://localhost:8003/api/v1/health

# Voice auth service
curl http://localhost:8001/api/v1/health

# Face auth service
curl http://localhost:8002/api/v1/health
```

**Response:**
```json
{
  "status": "healthy",
  "service": "banking-service",
  "version": "1.0.0",
  "mongodb": "connected",
  "redis": "connected",
  "rabbitmq": "connected"
}
```

---

## 10. Error Handling

### 10.1 HTTP Status Codes

| Code | Meaning | When Used |
|------|---------|-----------|
| 200 | OK | Successful operation |
| 400 | Bad Request | Invalid input, validation errors |
| 401 | Unauthorized | Invalid/expired token, biometric mismatch |
| 403 | Forbidden | Not allowed to access resource |
| 404 | Not Found | User/resource not found |
| 500 | Internal Server Error | Server-side errors |
| 503 | Service Unavailable | Biometric service unavailable |
| 504 | Gateway Timeout | Biometric service timeout |

### 10.2 Error Response Format

```json
{
  "detail": "User not found"
}
```

Or for validation errors:
```json
{
  "detail": [
    {
      "loc": ["body", "email"],
      "msg": "value is not a valid email address",
      "type": "value_error.email"
    }
  ]
}
```

### 10.3 Biometric Failure Responses

**Voice Verification Failed:**
```json
{
  "success": false,
  "otp_match": true,
  "voice_match": false,
  "error": "Voice mismatch (distance: 0.92)",
  "can_retry": true
}
```

**Face Verification Failed:**
```json
{
  "success": false,
  "error": "Face verification failed (distance: 0.75)"
}
```

**No Face Detected:**
```json
{
  "success": false,
  "embedding": null,
  "error": "No face detected in image"
}
```

### 10.4 Common Issues & Solutions

| Issue | Cause | Solution |
|-------|-------|----------|
| "Biometric service unavailable" | RabbitMQ not running | Start infrastructure: `./start-infra.sh` |
| "Biometric service timeout" | Model loading slow | Wait 60-90s on first request |
| "Voice mismatch" | Audio quality poor | Use quiet environment, speak clearly |
| "No face detected" | Face not visible | Ensure good lighting, face camera |
| "OTP expired" | Took too long | Generate new OTP, complete in 60s |
| "Token expired" | 24h session expired | Login again |

---

## Appendix A: API Quick Reference

### Authentication
| Method | Endpoint | Purpose |
|--------|----------|---------|
| POST | `/api/v1/auth/register` | Register with biometrics |
| POST | `/api/v1/auth/login` | Login with biometrics |
| POST | `/api/v1/auth/verify-biometrics` | Test biometric verification |

### Banking (requires auth)
| Method | Endpoint | Purpose |
|--------|----------|---------|
| GET | `/api/v1/banking/balance` | Get balance |
| POST | `/api/v1/banking/transfer/initiate` | Start transfer (get OTP) |
| POST | `/api/v1/banking/transfer/verify-otp` | Complete transfer |
| POST | `/api/v1/banking/transfer/regenerate-otp` | Get new OTP |
| DELETE | `/api/v1/banking/transfer/cancel` | Cancel pending transfer |
| GET | `/api/v1/banking/transactions` | Get history |
| GET | `/api/v1/banking/otp/generate` | Generate OTP |
| POST | `/api/v1/banking/otp/verify` | Verify OTP with voice |
| POST | `/api/v1/banking/intent` | Classify text intent |
| POST | `/api/v1/banking/voice-command` | Process voice command |

---

## Appendix B: Dependencies Summary

### Banking Service
- FastAPI, Uvicorn (API framework)
- Motor, PyMongo (MongoDB)
- Redis (Caching)
- aio-pika (RabbitMQ)
- python-jose (JWT)
- SpeechRecognition, pydub (Audio)
- scikit-learn (Intent classification)

### Voice Auth Service
- FastAPI, Uvicorn (API framework)
- SpeechBrain, PyTorch (Embeddings)
- soundfile, pydub (Audio processing)
- scipy (Distance calculations)
- aio-pika (RabbitMQ)

### Face Auth Service
- FastAPI, Uvicorn (API framework)
- face_recognition, dlib (Face processing)
- OpenCV, Pillow (Image processing)
- aio-pika (RabbitMQ)

---

*Documentation generated for VoiceBank Backend v1.0.0*

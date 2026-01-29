# VoiceBank Microservices Architecture

A microservice-based voice banking application with biometric authentication (voice + face), built with FastAPI, MongoDB, Redis, and RabbitMQ.

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                         Client (Swagger UI)                      │
└─────────────────────────────────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│                    Banking Service (Port 8003)                   │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────────┐  │
│  │    Auth     │  │   Banking   │  │    Intent/OTP           │  │
│  │   Routes    │  │   Routes    │  │    Processing           │  │
│  └─────────────┘  └─────────────┘  └─────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
         │                    │                    │
         │     RabbitMQ       │       MongoDB      │      Redis
         ▼     Messages       ▼                    ▼
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│  Voice Auth     │    │   Face Auth     │    │   MongoDB       │
│  Service        │    │   Service       │    │   + Redis       │
│  (Port 8001)    │    │   (Port 8002)   │    │                 │
└─────────────────┘    └─────────────────┘    └─────────────────┘
```

## Services

### 1. Voice Authentication Service (Port 8001)
- **Purpose**: Speaker embedding extraction and verification
- **Model**: SpeechBrain ECAPA-TDNN (192-dimensional embeddings)
- **Endpoints**:
  - `POST /api/v1/extract-embedding` - Extract voice embedding from audio
  - `POST /api/v1/verify` - Compare two embeddings
  - `POST /api/v1/verify-audio` - Compare two audio files directly

### 2. Face Authentication Service (Port 8002)
- **Purpose**: Face encoding extraction and verification
- **Model**: dlib ResNet (128-dimensional encodings)
- **Endpoints**:
  - `POST /api/v1/extract-embedding` - Extract face encoding from image
  - `POST /api/v1/verify` - Compare two encodings
  - `POST /api/v1/verify-image` - Compare two images directly
  - `POST /api/v1/detect` - Detect faces in image

### 3. Banking Service (Port 8003)
- **Purpose**: Main gateway, user management, banking operations
- **Endpoints**:
  - `POST /api/v1/auth/register` - Register with voice + face
  - `POST /api/v1/auth/login` - Login with biometric verification
  - `GET /api/v1/banking/balance` - Get account balance
  - `POST /api/v1/banking/transfer` - Transfer money
  - `GET /api/v1/banking/transactions` - Transaction history
  - `GET /api/v1/banking/otp/generate` - Generate voice OTP
  - `POST /api/v1/banking/otp/verify` - Verify spoken OTP
  - `POST /api/v1/banking/voice-command` - Process voice commands

## Technology Stack

| Component | Technology |
|-----------|------------|
| API Framework | FastAPI |
| Database | MongoDB |
| Cache/Session | Redis |
| Message Queue | RabbitMQ |
| Voice Model | SpeechBrain ECAPA-TDNN |
| Face Model | dlib ResNet (face_recognition) |
| Auth | JWT (python-jose) |

## Prerequisites

- macOS with Homebrew
- Python 3.9+
- ffmpeg (for audio processing)
- cmake (for dlib compilation)

## Quick Start

### 1. Install Infrastructure

```bash
cd services
chmod +x scripts/*.sh

# Install MongoDB, Redis, RabbitMQ via Homebrew
./scripts/setup.sh
```

### 2. Start Infrastructure Services

```bash
./scripts/start-infra.sh
```

### 3. Setup Python Environments

```bash
./scripts/setup-venvs.sh
```

> ⚠️ Note: Face auth service requires `dlib` which compiles from source and takes ~10 minutes.

### 4. Start All Services

```bash
./scripts/start-all.sh
```

### 5. Access Swagger UI

- Voice Auth: http://localhost:8001/docs
- Face Auth: http://localhost:8002/docs
- Banking: http://localhost:8003/docs

## Scripts Reference

| Script | Description |
|--------|-------------|
| `setup.sh` | Install infrastructure via Homebrew |
| `start-infra.sh` | Start MongoDB, Redis, RabbitMQ |
| `stop-infra.sh` | Stop infrastructure services |
| `setup-venvs.sh` | Create Python virtual environments |
| `start-all.sh` | Start all microservices |
| `stop-all.sh` | Stop all microservices |
| `status.sh` | Check status of all services |
| `logs.sh` | View service logs |

## API Testing Flow

### 1. Register User

```bash
curl -X POST "http://localhost:8003/api/v1/auth/register" \
  -F "email=user@example.com" \
  -F "user_id=john_doe" \
  -F "audio=@voice_sample.wav" \
  -F "face_image=@face_photo.jpg"
```

### 2. Login

```bash
curl -X POST "http://localhost:8003/api/v1/auth/login" \
  -F "email=user@example.com" \
  -F "audio=@voice_sample.wav" \
  -F "face_image=@face_photo.jpg"
```

### 3. Check Balance (with JWT)

```bash
curl -X GET "http://localhost:8003/api/v1/banking/balance" \
  -H "Authorization: Bearer <token>"
```

## Data Storage

### MongoDB Collections

**users**
```json
{
  "email": "user@example.com",
  "user_id": "john_doe",
  "balance": 10000.0,
  "voice_embedding": "<base64>",
  "voice_embedding_shape": [1, 192],
  "voice_embedding_version": "v1.0.0-ecapa-voxceleb",
  "face_embedding": "<base64>",
  "face_embedding_shape": [128],
  "face_embedding_version": "v1.0.0-dlib-resnet",
  "created_at": "2024-01-01T00:00:00Z"
}
```

**transactions**
```json
{
  "acc_email": "user@example.com",
  "sent_to_email": "recipient@example.com",
  "transaction_type": "Debit",
  "amount": 100.0,
  "timestamp": "2024-01-01T00:00:00Z"
}
```

### Redis Keys

| Key Pattern | TTL | Purpose |
|-------------|-----|---------|
| `session:{jti}` | 24h | JWT session data |
| `otp:{email}` | 60s | OTP verification data |
| `user:{email}` | 24h | User profile cache |

## Environment Variables

See `.env.example` in each service directory for configuration options.

## Embedding Versioning

Both voice and face embeddings include version tracking to handle model updates:

- `voice_embedding_version`: e.g., "v1.0.0-ecapa-voxceleb"
- `face_embedding_version`: e.g., "v1.0.0-dlib-resnet"

When upgrading models, users can be prompted to re-enroll if their embedding version doesn't match the current model version.

## Verification Thresholds

| Scenario | Voice Threshold | Face Tolerance |
|----------|-----------------|----------------|
| Login | 0.8 (cosine distance) | 0.6 (Euclidean) |
| OTP Verification | 0.85 (relaxed) | N/A |

## License

MIT

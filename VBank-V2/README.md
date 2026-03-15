# VBank-V2 — Voice Banking Microservices (Docker Edition)

A production-ready, Docker-deployable voice banking application with dual biometric authentication (voice + face), built with **FastAPI**, **MongoDB**, **Redis**, and inter-service HTTP communication.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                     Client  (Swagger UI / curl)                  │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                   Banking Service  (port 8003)                   │
│  ┌──────────┐  ┌──────────┐  ┌───────────┐  ┌───────────────┐  │
│  │  Auth    │  │ Banking  │  │  OTP      │  │ Intent / NLP  │  │
│  │  Routes  │  │ Routes   │  │  Engine   │  │ Classifier    │  │
│  └──────────┘  └──────────┘  └───────────┘  └───────────────┘  │
└──────────┬──────────────────────────┬───────────────────────────┘
           │  HTTP                    │  HTTP
           ▼                          ▼
┌──────────────────┐     ┌──────────────────┐     ┌──────────┐
│  Voice Auth      │     │  Face Auth       │     │ MongoDB  │
│  Service         │     │  Service         │     │ + Redis  │
│  (port 8001)     │     │  (port 8002)     │     │          │
│  ECAPA-TDNN      │     │  dlib ResNet     │     │          │
└──────────────────┘     └──────────────────┘     └──────────┘
```

## Key Changes from V1

| Aspect | V1 (VBank-updates) | V2 (VBank-V2) |
|--------|---------------------|---------------|
| Deployment | Manual shell scripts per service | Single `docker compose up` |
| Inter-service comm | RabbitMQ message queue | Direct HTTP (httpx) |
| Infrastructure | Install Mongo/Redis/RabbitMQ locally | All in Docker containers |
| Directory layout | Flat `app/` per service | Layered `api/`, `core/`, `db/` |
| RabbitMQ | Required | **Removed** — not needed |
| Error handling | Mixed | Consistent escalation to user |
| Health checks | Basic | Deep health (checks all deps) |

## Services

### 1. Voice Authentication Service (Port 8001)
- **Model:** SpeechBrain ECAPA-TDNN (192-dim embeddings)
- **Endpoints:**
  - `POST /api/v1/extract-embedding` — extract embedding from audio
  - `POST /api/v1/verify` — compare two embeddings (cosine distance)
  - `POST /api/v1/verify-audio` — compare two audio files
  - `GET  /api/v1/health` — health check

### 2. Face Authentication Service (Port 8002)
- **Model:** dlib ResNet (128-dim encodings)
- **Endpoints:**
  - `POST /api/v1/extract-embedding` — extract encoding from image
  - `POST /api/v1/verify` — compare two encodings (Euclidean distance)
  - `POST /api/v1/verify-image` — compare two images
  - `POST /api/v1/detect` — detect faces in image
  - `GET  /api/v1/health` — health check

### 3. Banking Service — Main Gateway (Port 8003)
- **Auth:**
  - `POST /api/v1/auth/register` — register with voice + face biometrics
  - `POST /api/v1/auth/login` — dual biometric login → JWT
  - `POST /api/v1/auth/verify-biometrics` — test/step-up verification
- **Banking:**
  - `GET  /api/v1/banking/balance` — account balance
  - `POST /api/v1/banking/transfer/initiate` — start OTP-secure transfer
  - `POST /api/v1/banking/transfer/verify-otp` — verify OTP + voice → execute
  - `POST /api/v1/banking/transfer/regenerate-otp` — new OTP for pending tx
  - `DEL  /api/v1/banking/transfer/cancel` — cancel pending transfer
  - `GET  /api/v1/banking/transactions` — paginated history
  - `GET  /api/v1/banking/otp/generate` — standalone OTP
  - `POST /api/v1/banking/otp/verify` — standalone OTP + voice verify
  - `POST /api/v1/banking/intent` — classify text intent
  - `POST /api/v1/banking/voice-command` — end-to-end voice command
- **Health:**
  - `GET  /health` — deep health (Mongo, Redis, voice-auth, face-auth)

---

## Quick Start

### Prerequisites
- **Docker** & **Docker Compose** (v2+)

### 1. Clone & configure

```bash
cd VBank-V2
cp .env.example .env          # Edit secrets if desired
```

### 2. Build & launch everything

```bash
docker compose up --build
```

First build takes ~10-15 min (dlib compiles from source, SpeechBrain downloads model).
Subsequent starts are fast thanks to Docker layer caching and volume-persisted models.

### 3. Access Swagger UI

| Service | URL |
|---------|-----|
| Voice Auth | http://localhost:8001/docs |
| Face Auth  | http://localhost:8002/docs |
| Banking    | http://localhost:8003/docs |

### 4. Stop

```bash
docker compose down            # Keeps data volumes
docker compose down -v         # Also removes data
```

---

## API Testing Flow

### 1. Register

```bash
curl -X POST "http://localhost:8003/api/v1/auth/register" \
  -F "email=alice@example.com" \
  -F "user_id=alice" \
  -F "audio=@voice_sample.wav" \
  -F "face_image=@face_photo.jpg"
```

### 2. Login

```bash
curl -X POST "http://localhost:8003/api/v1/auth/login" \
  -F "email=alice@example.com" \
  -F "audio=@voice_sample.wav" \
  -F "face_image=@face_photo.jpg"
```

Save the `access_token` from the response.

### 3. Check Balance

```bash
curl -H "Authorization: Bearer <TOKEN>" \
  http://localhost:8003/api/v1/banking/balance
```

### 4. Transfer (OTP-secured, 2-step)

**Step 1 — Initiate:**
```bash
curl -X POST "http://localhost:8003/api/v1/banking/transfer/initiate" \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"recipient_user_id": "bob", "amount": 100}'
```
→ returns `transaction_token` + `otp_text` (e.g. "five three two one")

**Step 2 — Verify OTP & Execute:**
```bash
curl -X POST "http://localhost:8003/api/v1/banking/transfer/verify-otp" \
  -H "Authorization: Bearer <TOKEN>" \
  -F "audio=@otp_spoken.wav" \
  -F "transaction_token=<TOKEN_FROM_STEP1>"
```

### 5. Voice Command

```bash
curl -X POST "http://localhost:8003/api/v1/banking/voice-command" \
  -H "Authorization: Bearer <TOKEN>" \
  -F "audio=@command.wav"
```

---

## Project Structure

```
VBank-V2/
├── docker-compose.yml             # Full orchestration
├── .env / .env.example            # Configuration
├── README.md
└── services/
    ├── voice-auth/                # Port 8001
    │   ├── Dockerfile
    │   ├── requirements.txt
    │   └── app/
    │       ├── main.py            # FastAPI entry
    │       ├── config.py          # Settings
    │       ├── api/
    │       │   ├── routes.py      # HTTP endpoints
    │       │   └── schemas.py     # Pydantic models
    │       └── core/
    │           └── voice_processor.py  # ECAPA-TDNN logic
    │
    ├── face-auth/                 # Port 8002
    │   ├── Dockerfile
    │   ├── requirements.txt
    │   └── app/
    │       ├── main.py
    │       ├── config.py
    │       ├── api/
    │       │   ├── routes.py
    │       │   └── schemas.py
    │       └── core/
    │           └── face_processor.py   # dlib face_recognition
    │
    └── banking/                   # Port 8003
        ├── Dockerfile
        ├── requirements.txt
        └── app/
            ├── main.py
            ├── config.py
            ├── api/
            │   ├── schemas.py     # All request/response models
            │   └── routes/
            │       ├── auth.py    # Register, login, verify
            │       └── banking.py # Balance, transfer, OTP, intent
            ├── core/
            │   ├── auth.py        # JWT + sessions
            │   ├── biometric_client.py  # HTTP → voice/face services
            │   ├── intent.py      # TF-IDF intent classifier
            │   └── otp.py         # OTP gen/verify + speech-to-text
            └── db/
                ├── mongodb.py     # Connection + collections
                ├── redis_client.py # Sessions, OTP, cache
                └── repository.py  # User & transaction CRUD
```

---

## Security Model

| Feature | Implementation |
|---------|---------------|
| Authentication | JWT (HS256, 24h) stored in Redis |
| Registration | Voice + face embedding enrollment |
| Login | Dual biometric: voice (cosine ≤ 0.75) + face (Euclidean ≤ 0.6) |
| Transfers | 2-step: OTP speech verification + voice biometric |
| OTP | 4-digit, 60s TTL, single-use, fuzzy match (85%) |
| Voice commands | Read-only execution; transfers require OTP flow |
| Sessions | Redis-backed with explicit revocation support |

## Verification Thresholds

| Scenario | Voice (cosine dist) | Face (Euclidean dist) |
|----------|--------------------|-----------------------|
| Login | ≤ 0.75 | ≤ 0.6 |
| OTP verify | ≤ 0.85 (relaxed) | N/A |

---

## Cloud Deployment

The entire stack is Docker-based. To deploy:

1. Push images to a container registry (ECR, GCR, Docker Hub)
2. Set env vars for production MongoDB/Redis (or use managed services)
3. Deploy via:
   - **AWS ECS / Fargate**
   - **Google Cloud Run**
   - **Azure Container Apps**
   - **Kubernetes** (`docker compose` → Kompose or write manifests)

For production, update `.env`:
- Strong `JWT_SECRET_KEY`
- Managed MongoDB Atlas URL
- Managed Redis (ElastiCache / Memorystore)
- Restrict CORS origins

---

## Data Storage

### MongoDB Collections

**users**
```json
{
  "email": "alice@example.com",
  "user_id": "alice",
  "balance": 10000.0,
  "voice_embedding": "<base64>",
  "voice_embedding_shape": [1, 192],
  "voice_embedding_version": "v1.0.0-ecapa-voxceleb",
  "face_embedding": "<base64>",
  "face_embedding_shape": [128],
  "face_embedding_version": "v1.0.0-dlib-resnet",
  "created_at": "2024-01-01T00:00:00Z",
  "updated_at": "2024-01-01T00:00:00Z"
}
```

**transactions**
```json
{
  "acc_email": "alice@example.com",
  "sent_to_email": "bob@example.com",
  "transaction_type": "Debit",
  "amount": 100.0,
  "timestamp": "2024-01-01T00:00:00Z"
}
```

### Redis Key Patterns

| Pattern | TTL | Purpose |
|---------|-----|---------|
| `session:{jti}` | 24 h | JWT session |
| `otp:{email}` | 60 s | OTP data |
| `user:{email}` | 24 h | Profile cache |
| `pending_tx:{token}` | 5 min | Pending transfer |

---

## License

MIT

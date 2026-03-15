# Application Architecture

This is a static analysis and internal architecture trace of the Banking FastAPI service in this workspace. All conclusions are derived solely from source code.

Key files and responsibilities
- `app/__init__.py` — FastAPI application object, lifespan (startup/shutdown), router registration, CORS middleware, health endpoint.
- `app/config.py` — configuration via Pydantic `Settings` (Mongo, Redis, JWT, OTP, thresholds).
- `app/api/routes/auth.py` — authentication endpoints (register, login, verify-biometrics).
- `app/api/routes/banking.py` — banking endpoints (balance, transfer, otp, intent, voice-command).
- `app/api/schemas.py` — Pydantic request/response models used by endpoints.
- `app/core/auth.py` — JWT creation/decoding and session management (Redis-backed).
- `app/core/biometric_client.py` — HTTP client wrapper to call `voice-auth` and `face-auth` microservices.
- `app/core/otp.py` — OTP generation, storage helpers and audio transcription.
- `app/core/intent.py` — intent classifier and entity extractor (TF-IDF + LogisticRegression).
- `app/db/mongodb.py` — Motor client, collection helpers, index creation.
- `app/db/redis_client.py` — Redis client and helpers: sessions, OTP cache, user cache.
- `app/db/repository.py` — repository: CRUD operations on `users` and `transactions` and `transfer_money` business logic.


## Router hierarchy

- `app.include_router(auth_router)` where `auth_router` is `APIRouter(prefix="/api/v1/auth")` — `app/api/routes/auth.py`.
- `app.include_router(banking_router)` where `banking_router` is `APIRouter(prefix="/api/v1/banking")` — `app/api/routes/banking.py`.

Global middleware: `CORSMiddleware` configured to allow all origins/headers/methods (in `app/__init__.py`).


# Endpoint Overview

Enumerated endpoints found in code (filename / handler):

- `POST /api/v1/auth/register` — `app/api/routes/auth.py` : `register`
- `POST /api/v1/auth/login` — `app/api/routes/auth.py` : `login`
- `POST /api/v1/auth/verify-biometrics` — `app/api/routes/auth.py` : `verify_biometrics`

- `GET  /api/v1/banking/balance` — `app/api/routes/banking.py` : `get_balance`
- `POST /api/v1/banking/transfer/initiate` — `app/api/routes/banking.py` : `initiate_secure_transfer`
- `POST /api/v1/banking/transfer/verify-otp` — `app/api/routes/banking.py` : `verify_transfer_otp`
- `POST /api/v1/banking/transfer/regenerate-otp` — `app/api/routes/banking.py` : `regenerate_transfer_otp`
- `DELETE /api/v1/banking/transfer/cancel` — `app/api/routes/banking.py` : `cancel_pending_transfer`
- `GET  /api/v1/banking/transactions` — `app/api/routes/banking.py` : `get_transactions`
- `GET  /api/v1/banking/otp/generate` — `app/api/routes/banking.py` : `generate_otp`
- `POST /api/v1/banking/otp/verify` — `app/api/routes/banking.py` : `verify_otp`
- `POST /api/v1/banking/intent` — `app/api/routes/banking.py` : `classify_intent`
- `POST /api/v1/banking/voice-command` — `app/api/routes/banking.py` : `process_voice_command`

All banking endpoints rely on the dependency `get_current_user` (JWT+Redis session) from `app/core/auth.py` unless explicitly not listed as depending on it.


# Banking Endpoints — Deep Execution Tracing

Below are step-by-step traces for the most security-sensitive banking endpoints: balance, transfer (initiate + verify), transaction history, and OTP verification.


## Balance — GET /api/v1/banking/balance

Path (code): `app/api/routes/banking.py` -> `get_balance`

Flow:
1. FastAPI resolves `get_current_user` (dependency). See Authentication Flow.
2. Handler calls `get_user_by_email(current_user['email'])` — `app/db/repository.py`.
   - `get_user_by_email` optionally returns cached profile via Redis `get_cached_user_profile`, otherwise queries MongoDB `users` collection via `get_users_collection().find_one`.
3. Returns `BalanceResponse(email, user_id, balance)`.

Notes: simple read path; protected via JWT.


## Transfer (initiate) — POST /api/v1/banking/transfer/initiate

Path (code): `app/api/routes/banking.py` -> `initiate_secure_transfer`

Flow:
1. `get_current_user` authenticates request.
2. Lookup recipient by `get_user_by_identifier(request.recipient_user_id)` — search by `user_id` or `email` case-insensitive (MongoDB regex query).
3. Prevent transfers to self.
4. Check sender balance via `get_user_by_email(current_user['email'])`.
5. If balance sufficient, create `token = uuid4()` and store a `pending` dict in Redis key `pending_tx:{token}` for TTL `PENDING_TX_TTL` (config default 300s).
6. Create OTP via `create_and_store_otp(email)` — `app/core/otp.py`:
   - `generate_otp` creates numeric digits and a spoken text (e.g., 'five two three one').
   - `store_otp` writes OTP data to Redis under key `otp:{email}` with TTL from settings.
7. Return `TransferInitiateResponse` with `transaction_token` and `otp_text` (spoken OTP) and expiry.

Key code references:
- Redis write: `get_redis().setex(f"pending_tx:{token}", settings.PENDING_TX_TTL, json.dumps(pending))` — `app/api/routes/banking.py`
- OTP write: `store_otp(email, {"otp_digits": digits, "otp_text": text, ...})` — `app/core/otp.py` -> `app/db/redis_client.py`


## Transfer (verify) — POST /api/v1/banking/transfer/verify-otp

Path (code): `app/api/routes/banking.py` -> `verify_transfer_otp`

Flow (step-by-step):
1. `get_current_user` authenticates token.
2. Read audio upload bytes → must be non-empty.
3. Read `pending` payload from Redis using `transaction_token`. If missing → 404 (expired/not found).
4. Verify `pending['sender_email'] == current_user['email']` — guard against token misuse.
5. Load fresh `user` record (no cache) via `get_user_by_email(..., use_cache=False)` to obtain the latest embeddings and balance.
6. Transcribe audio to text using `transcribe_audio_bytes` — `app/core/otp.py`.
   - Writes temporary file, uses `pydub.AudioSegment` to normalize sample rate/channels and `speech_recognition.Recognizer` (Google recognizer) to get text.
7. Verify OTP text with `verify_otp_text(email, spoken)` — compares similarity (difflib.SequenceMatcher) between expected spoken OTP and user-spoken text; accepts if similarity >= 0.85.
8. If OTP verification OK: perform voice biometric verification by calling `verify_voice` in `app/core/biometric_client.py`.
   - `verify_voice` either extracts embedding from audio (`/extract-embedding`) and then POSTs `/verify` to `voice-auth` service or posts embeddings directly for verification.
9. If voice verify succeeds (uses relaxed threshold `VOICE_VERIFY_THRESHOLD_OTP` from config), delete OTP via `delete_user_otp(email)` and execute `transfer_money(...)` in `app/db/repository.py`.
10. `transfer_money`:
    a. Load sender and recipient via repository queries.
    b. Check balance again.
    c. Compute `new_sender_bal` and `new_recipient_bal`.
    d. Call `update_user_balance` for sender then for recipient (two separate MongoDB update operations).
    e. Insert two transaction documents (Debit, Credit) via `create_transaction`.
    f. Return success dict with `transaction_id` (debit tx) and `new_balance`.
11. On success, remove pending transfer Redis key and return `TransferVerifyResponse(success=True, ...)`.

Important transactional & security observations:
- No MongoDB session/transaction is used for the multi-document update/inserts. `transfer_money` performs multiple independent operations. This leaves room for partial failure (e.g., sender balance updated but recipient update fails), creating inconsistent state.
- No optimistic locking or conditional update (e.g., update with previous-balance check) is performed. Concurrent transfer requests can read the same initial balance and both succeed, producing overdrafts.
- No idempotency guard is enforced at the transfer execution step, making replay/duplicate requests risky.


# Execution Pipeline (generic)

Text flow diagram (logical):

Client
  │
  ▼
FastAPI Router (`/api/v1/banking`)
  │
  ▼
Auth Dependency (`get_current_user`) — decode JWT + fetch Redis session
  │
  ▼
Handler (e.g., `verify_transfer_otp`)
  │
  ├─ Redis (pending transfer, OTP) for ephemeral state
  ├─ Biometric HTTP client → `voice-auth` / `face-auth` services
  ├─ OTP transcription (local pydub + speech_recognition)
  └─ Repository (MongoDB) for persistent user + transactions
      └─ transactions collection (`create_transaction` inserts)


# Authentication & User Verification (detailed)

Mechanism overview (source: `app/core/auth.py` and `app/api/routes/auth.py`):

Token issuance:
- `create_access_token(email, user_id)` builds a JWT with `sub`, `user_id`, `jti`, `exp`, `iat`, signed with `settings.JWT_SECRET_KEY` (HS256) — `app/core/auth.py`.
- `create_user_session` stores session payload in Redis key `session:{jti}` via `set_session`.

Token validation (dependency `get_current_user`):
- `decode_token` uses `jose.jwt.decode` with the same secret; invalid/expired tokens raise HTTP 401.
- After decode, `get_current_user` calls `get_session(jti)` and returns a dict with `email`, `user_id`, `jti`, and `session` (the Redis session payload) to handlers.

Key security characteristics and caveats:
- JWT signature and expiry are enforced by `jose`.
- Session store exists but code does not explicitly abort if `get_session(jti)` returns `None`; handlers get the `session` field (could be null). The presence/absence handling of Redis session is not strictly defined at dependency level beyond including it in return value.
- The JWT secret is present in `app/config.py` default; in deployment it should be injected via environment variables (the code uses Pydantic `Settings` and `.env` support).


# Internal Banking Logic — Business rules

Core repository functions (business logic) live in `app/db/repository.py`.

Balance retrieval:
- `get_user_by_email` returns cached profile from Redis or queries MongoDB. Cache invalidation occurs after `update_user_balance`.

Transfer safety checks (in code):
- Verify recipient exists and is not the sender.
- Check sender balance before initiation and before final transfer execution.
- Require OTP verification (spoken) + voice biometric verification at transfer execution.

Failure handling:
- Lots of early returns with HTTPException or TransferVerifyResponse containing error and `can_retry` when transcription/voice service is unavailable.


# Database Layer Analysis

MongoDB (`app/db/mongodb.py`):
- `users` collection: unique indexes on `email` and `user_id`.
- `transactions` collection: indexes on `acc_email` and `timestamp`.

Repository access (`app/db/repository.py`):
- Insert user: `create_user` inserts document with profile, embeddings, and balance.
- Query user: `get_user_by_email`, `get_user_by_identifier`.
- Update balance: `update_user_balance` performs an `update_one({email}, { $set: { balance }})` and invalidates Redis cached user profile.

Transaction safety & atomicity analysis:
- `transfer_money` performs multiple discrete operations: read sender, read recipient, compute new balances, call `update_user_balance` for both, then insert transaction records. No `with client.start_session()` or `with session.start_transaction():` is used.
- Consequences:
  - Partial failure risk: if an error occurs between updating sender and updating recipient (or between balance updates and tx inserts), the system can end up with inconsistent balances and missing transaction records.
  - Race conditions: concurrent transfers may each read the same initial sender balance and both proceed, allowing overdraw.
  - No atomic compare-and-swap update (e.g., `update_one({'email': e, 'balance': {'$gte': amount}}, {'$inc': {'balance': -amount}})`) is used to ensure correctness under concurrency.


# External Services & Calls

- `voice-auth` microservice (via HTTP): endpoints used are `/api/v1/extract-embedding` and `/api/v1/verify` — called by `app/core/biometric_client.py` using an Async `httpx.AsyncClient` initialized at app lifespan start.
- `face-auth` microservice: similar endpoints and usage.
- `speech_recognition` Google API: used by `app/core/otp.py` via `recognize_google` (this is an external network call inside the process).

Notes:
- Biometric client (`app/core/biometric_client.py`) must be started at app startup (`start_http_client()` called from lifespan in `app/__init__.py`). If not started, calls raise runtime errors.


# Security Review (per-stage)

Authentication & Sessions:
- JWT: tokens are signed and include expiry. Token signature/expiration validated.
- Session: Redis contains `session:{jti}`. The dependency returns the session but does not explicitly require session presence; consider enforcing session presence to allow server-side revocation.
- Secret management: default secret present in `app/config.py`. Ensure production secrets are provided through environment variables.

Authorization:
- All banking endpoints rely on JWT-based authentication but do not implement RBAC beyond matching `sender_email` for pending transfers.

OTP & Voice verification:
- OTP generation and spoken OTP approach is novel but returns the spoken OTP text in the response (so the client receives the OTP immediately). The security model relies on the user's ability to play or speak back the OTP (step-up security with voice biometric). Returning OTP text may be acceptable in a closed app flow but can be risky if the client is compromised.
- OTP verification uses fuzzy matching via `difflib.SequenceMatcher` with threshold 0.85; this allows some tolerance but may be vulnerable to false positives or to crafted speech.
- Speech recognizer uses Google recognizer — transcribed text is passed into similarity checks; network or privacy implications exist.

Biometric verification:
- Biometric checks are performed by separate microservices. The banking service calls them synchronously via HTTP.
- Failure modes: biometric services may be unavailable; handlers typically return `voice service unavailable` with `can_retry=True` for OTP/transfer flows.

Data integrity & concurrency:
- `transfer_money` is not atomic. Potential for race conditions and inconsistent state exists.
- Recommendation: use MongoDB transactions (multi-document session) or an update with conditional checks (e.g., `$inc` with a precondition), and an idempotency token for transfer execution.

Other surface issues:
- No rate limiting or brute-force protections visible in this code; OTP or login endpoints may be brute-forced.
- Large file uploads are accepted (audio/image) without a strict size limit check; consider validating file size and type.
- CORS is open to all origins which may be broader than desirable.
- Sensitive configuration (DB URLs, JWT secret) must be provided through secure environment variables (Pydantic Settings supports `.env`).


# Text Diagrams

Architecture diagram (high-level):

Client
  │
  ▼
Banking FastAPI (`app/__init__.py`)
  ├─ Auth Router (`/api/v1/auth`) — registration, login
  ├─ Banking Router (`/api/v1/banking`) — balance, transfer, otp, intent
  ├─ Redis (sessions, OTPs, pending_tx, caches) — `app/db/redis_client.py`
  ├─ MongoDB (users, transactions) — `app/db/mongodb.py`
  └─ Biometric HTTP client → `voice-auth` & `face-auth` services — `app/core/biometric_client.py`


Transfer execution flow (linear):

Client (POST transfer/initiate)
  │
  ▼
Banking API — create pending_tx in Redis + generate OTP
  │
  ▼
Client speaks OTP and sends audio with transaction_token → POST transfer/verify-otp
  │
  ▼
Banking API:
  ├─ Transcribe audio (speech_recognition)
  ├─ Verify OTP text (Redis lookup)
  ├─ Verify voice via `voice-auth` microservice
  └─ On success call `transfer_money` (MongoDB updates + transaction inserts)


# Code References (where to look)

- App entry & routers: `app/__init__.py`
- Config: `app/config.py`
- Auth endpoints: `app/api/routes/auth.py`
- Banking endpoints: `app/api/routes/banking.py`
- Auth dependency + JWT/session: `app/core/auth.py`
- Biometric HTTP client: `app/core/biometric_client.py`
- OTP & transcription: `app/core/otp.py`
- Intent classifier: `app/core/intent.py`
- Redis helpers + session store: `app/db/redis_client.py`
- MongoDB access + repository: `app/db/mongodb.py`, `app/db/repository.py`


# Recommended Remediations (concise)

1. Atomic transfers: implement MongoDB multi-document transactions (sessions) or use conditional updates (`$inc` + precondition) to prevent race conditions and partial failures.
2. Idempotency: require and check an idempotency key on transfer execution to prevent duplicate transfers on retries/replays.
3. Session enforcement: in `get_current_user`, treat missing Redis session as invalid (optional revocation) if that is desired for server-side logout.
4. Secret management: ensure `JWT_SECRET_KEY` and DB credentials are not committed and are provided securely at runtime.
5. Limit file upload sizes and validate MIME types for audio and images.
6. Consider reducing CORS origin wildcard in production.
7. Add rate limiting (login/OTP endpoints) and brute-force protection for OTP attempts.
8. Consider returning OTP via an out-of-band channel rather than rendering it in the JSON response if stricter secrecy is required.


# Final Summary

This service is organized with a clear separation of responsibilities: HTTP API, core biometric/OTP/intent helpers, and data-access repository. The banking flows implement strong multi-factor verification for transfers (OTP + voice biometrics). The primary weaknesses found are in transfer atomicity and concurrency control, OTP exposure in responses, and lacking server-side enforcement of session revocation. External dependencies (voice/face microservices and Google recognizer) are invoked synchronously and must be reliable for critical operations.

Files to inspect for any follow-up changes:
- `app/api/routes/banking.py`
- `app/db/repository.py`
- `app/core/auth.py`
- `app/core/biometric_client.py`
- `app/core/otp.py`

Report generated from static source analysis of the codebase present in this workspace.

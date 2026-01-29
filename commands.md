# VoiceBank Microservices: Commands & Setup Guide

## Overview
This document summarizes the key commands, scripts, and troubleshooting steps for the VoiceBank microservices architecture, including solutions to common issues (e.g., TorchCodec error), and a reference for all setup and management scripts.

---

## 1. TorchCodec Error & Solution

**Problem:**
```
Voice embedding extraction failed: TorchCodec is required for load_with_torchcodec. Please install torchcodec to use this function.
```

**Root Cause:**
- Newer `torchaudio.load()` requires TorchCodec backend, which is not always available or desired.

**Solution:**
- Use `soundfile` for audio loading and `scipy.signal.resample` for resampling in `voice_processor.py`:

```python
# Load audio using soundfile (avoids torchcodec dependency)
audio_data, sample_rate = sf.read(audio_path)
# Resample to 16kHz if needed using scipy
if sample_rate != 16000:
    num_samples = int(len(audio_data) * 16000 / sample_rate)
    audio_data = signal.resample(audio_data, num_samples)
# Convert to torch tensor for SpeechBrain
waveform = torch.tensor(audio_data, dtype=torch.float32).unsqueeze(0)
```

- Keep `torchaudio` installed for SpeechBrain, but do not use it for direct audio loading.
- Pin `huggingface_hub` to `<1.0.0` for SpeechBrain compatibility.

---

## 2. Service Health & Status

- All services (Voice Auth, Face Auth, Banking) and infrastructure (MongoDB, Redis, RabbitMQ) can be checked with:

```sh
./scripts/status.sh
```

- Health endpoints:
  - Voice Auth:     http://localhost:8001/api/v1/health
  - Face Auth:      http://localhost:8002/api/v1/health
  - Banking:        http://localhost:8003/api/v1/health

---

## 3. One-Click Setup & Reset

- **Full setup from scratch:**

```sh
./scripts/setup-all.sh
```
- **Force recreate all conda envs:**
```sh
./scripts/setup-all.sh --force
```
- **Full reset (remove envs, logs, temp):**
```sh
./scripts/reset.sh
```

---

## 4. Service Management

- **Start all services:**
```sh
./scripts/start-all.sh
```
- **Stop all services:**
```sh
./scripts/stop-all.sh
```
- **Start/stop infrastructure:**
```sh
./scripts/start-infra.sh
./scripts/stop-infra.sh
```
- **View logs:**
```sh
./scripts/logs.sh
```

---

## 5. Testing Embedding Extraction

- Test the embedding extraction endpoint (replace path as needed):

```sh
curl -X POST "http://localhost:8001/api/v1/extract-embedding" -F "audio=@/path/to/audio.wav"
```
- Should return a JSON with `success: true` and an embedding vector.

---

## 6. Requirements (voice-auth-service)

- Key dependencies in `requirements.txt`:
  - fastapi, uvicorn, python-multipart
  - speechbrain, torch, torchaudio
  - huggingface_hub>=0.20.0,<1.0.0
  - soundfile, scipy, numpy
  - pika, aio-pika, python-dotenv, loguru

---

## 7. Troubleshooting

- **TorchCodec error:**
  - Confirm `voice_processor.py` uses `soundfile` for audio loading.
  - Ensure `requirements.txt` includes `soundfile` and correct `huggingface_hub` version.
- **Service not starting:**
  - Check logs in `services/logs/voice-auth-service.log` (or other service logs).
  - Use `./scripts/status.sh` to verify health.
- **Port conflicts:**
  - Kill stuck processes: `lsof -ti :8001 | xargs kill -9`

---

## 8. Swagger UI

- Voice Auth:  http://localhost:8001/docs
- Face Auth:   http://localhost:8002/docs
- Banking:     http://localhost:8003/docs

---

## 9. Example: Manual Service Start (for debugging)

```sh
cd VBank-updates/services/voice-auth-service
conda activate voicebank-voice-auth-service
python -m uvicorn main:app --host 0.0.0.0 --port 8001 --log-level info
```

---

## 10. Useful Commands

- Check MongoDB data dir:
```sh
ls -la /opt/homebrew/var/mongodb/ | head -10
```
- Start mongod manually:
```sh
mongod --config /opt/homebrew/etc/mongod.conf --fork
```
- Install Python 3.11 (if needed):
```sh
brew install python@3.11
```

---

## 11. Directory Structure (partial)

```
VBank-updates/
  services/
    voice-auth-service/
      app/
      requirements.txt
      ...
    face-auth-service/
    banking-service/
    scripts/
      setup-all.sh
      setup-conda-envs.sh
      start-all.sh
      ...
```

---

## Directory Structure (Key Parts)

```
VoiceBank_FastAPI/
├── README.md
├── commands.md
├── VBank-updates/
│   ├── README.md
│   ├── services/
│   │   ├── README.md
│   │   ├── banking-service/
│   │   │   ├── app/
│   │   │   ├── main.py
│   │   │   └── requirements.txt
│   │   ├── face-auth-service/
│   │   │   ├── app/
│   │   │   ├── main.py
│   │   │   └── requirements.txt
│   │   ├── voice-auth-service/
│   │   │   ├── app/
│   │   │   │   ├── config.py
│   │   │   │   ├── message_queue.py
│   │   │   │   ├── routes.py
│   │   │   │   └── voice_processor.py
│   │   │   ├── main.py
│   │   │   └── requirements.txt
│   │   ├── scripts/
│   │   │   ├── setup-all.sh
│   │   │   ├── setup-conda-envs.sh
│   │   │   ├── setup.sh
│   │   │   ├── start-all.sh
│   │   │   ├── stop-all.sh
│   │   │   ├── start-infra.sh
│   │   │   ├── stop-infra.sh
│   │   │   ├── status.sh
│   │   │   ├── logs.sh
│   │   │   ├── reset.sh
│   │   │   └── restart-all.sh
│   │   ├── logs/
│   │   └── .pids/
│   └── voice_recognition/
│       ├── app/
│       │   ├── static/
│       │   │   ├── scripts/
│       │   │   └── styles/
│       │   ├── auth.py
│       │   ├── config.py
│       │   ├── intent.py
│       │   ├── models.py
│       │   ├── utils.py
│       │   └── voice_auth.py
│       ├── pretrained_model/
│       ├── templates/
│       ├── requirement1.txt
│       └── run.py
```

---

## Key Commands (Quick Reference)

### Setup & Reset
- One-click full setup: `./scripts/setup-all.sh`
- Force recreate all envs: `./scripts/setup-all.sh --force`
- Full reset (remove envs, logs, temp): `./scripts/reset.sh`

### Service Management
- Start all services: `./scripts/start-all.sh`
- Stop all services: `./scripts/stop-all.sh`
- Start infrastructure: `./scripts/start-infra.sh`
- Stop infrastructure: `./scripts/stop-infra.sh`
- View status: `./scripts/status.sh`
- View logs: `./scripts/logs.sh`

### Manual Service Start (Debugging)
- Voice Auth:
  ```sh
  cd VBank-updates/services/voice-auth-service
  conda activate voicebank-voice-auth-service
  python -m uvicorn main:app --host 0.0.0.0 --port 8001 --log-level info
  ```

### Health & Testing
- Health endpoints:
  - Voice Auth:     http://localhost:8001/api/v1/health
  - Face Auth:      http://localhost:8002/api/v1/health
  - Banking:        http://localhost:8003/api/v1/health
- Test embedding extraction:
  ```sh
  curl -X POST "http://localhost:8001/api/v1/extract-embedding" -F "audio=@/path/to/audio.wav"
  ```

### Troubleshooting
- Kill stuck process on port 8001: `lsof -ti :8001 | xargs kill -9`
- Check MongoDB data dir: `ls -la /opt/homebrew/var/mongodb/ | head -10`
- Start mongod manually: `mongod --config /opt/homebrew/etc/mongod.conf --fork`
- Install Python 3.11: `brew install python@3.11`

### Swagger UI
- Voice Auth:  http://localhost:8001/docs
- Face Auth:   http://localhost:8002/docs
- Banking:     http://localhost:8003/docs

---

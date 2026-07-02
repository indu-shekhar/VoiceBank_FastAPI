FROM python:3.11-slim

WORKDIR /app

# System deps for audio processing, ML libraries, and C extension builds (IndicTransToolkit)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libsndfile1 \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

# Install PyTorch CPU wheel first — it's ~150 MB and needs a long timeout.
# Separate layer means a timeout here only retries this step, not all packages.
RUN pip install --no-cache-dir --timeout=600 \
    "torch>=2.0.0" \
    --index-url https://download.pytorch.org/whl/cpu

RUN pip install --no-cache-dir --timeout=300 -r requirements.txt

COPY . .

# Point HuggingFace and faster-whisper caches to the volume-mounted path so
# model weights survive container restarts without re-downloading (~2 GB total).
ENV HF_HOME=/tmp/nlp_models
ENV TRANSFORMERS_CACHE=/tmp/nlp_models

EXPOSE 8003

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8003"]

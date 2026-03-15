"""
Voice Processor — ECAPA-TDNN embedding extraction & cosine-distance verification.
"""
import os
import uuid
import warnings
from pathlib import Path
from typing import Tuple

import numpy as np
import torch
import soundfile as sf
from scipy.spatial.distance import cdist
from scipy import signal
from loguru import logger

from app.config import get_settings

settings = get_settings()

# ---------------------------------------------------------------------------
# Lazy-loaded model singleton
# ---------------------------------------------------------------------------
_embedding_model = None


def get_embedding_model():
    """Lazy-load SpeechBrain ECAPA-TDNN speaker embedding model."""
    global _embedding_model
    if _embedding_model is not None:
        return _embedding_model

    from speechbrain.inference.speaker import SpeakerRecognition

    warnings.filterwarnings("ignore", message=".*use_auth_token.*")
    warnings.filterwarnings("ignore", category=FutureWarning)

    logger.info("Loading SpeechBrain ECAPA-TDNN model …")
    try:
        _embedding_model = SpeakerRecognition.from_hparams(
            source=settings.EMBEDDING_MODEL,
            savedir=settings.MODEL_CACHE_DIR,
            run_opts={"device": "cpu"},
        )
        logger.info("Speaker embedding model loaded successfully")
    except Exception as e:
        logger.error(f"Model loading failed: {e}")
        raise
    return _embedding_model


# ---------------------------------------------------------------------------
# Audio helpers
# ---------------------------------------------------------------------------

def _ensure_temp_dir() -> Path:
    p = Path(settings.TEMP_DIR)
    p.mkdir(parents=True, exist_ok=True)
    return p


def convert_audio_to_wav(audio_bytes: bytes, filename: str = "audio") -> str:
    """Convert arbitrary audio bytes → 16 kHz mono WAV, return path."""
    from pydub import AudioSegment

    tmp = _ensure_temp_dir()
    uid = uuid.uuid4().hex[:8]
    in_path = tmp / f"{uid}_in"
    out_path = tmp / f"{uid}_out.wav"

    in_path.write_bytes(audio_bytes)
    try:
        seg = AudioSegment.from_file(str(in_path))
        seg = seg.set_frame_rate(16000).set_channels(1)
        seg.export(str(out_path), format="wav")
        return str(out_path)
    finally:
        in_path.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Embedding extraction
# ---------------------------------------------------------------------------

def extract_embedding(audio_path: str) -> np.ndarray:
    """Return (1, 192) speaker embedding from a WAV file."""
    model = get_embedding_model()

    audio_data, sr = sf.read(audio_path)
    if len(audio_data.shape) > 1:
        audio_data = np.mean(audio_data, axis=1)
    if sr != 16000:
        audio_data = signal.resample(audio_data, int(len(audio_data) * 16000 / sr))

    waveform = torch.tensor(audio_data, dtype=torch.float32).unsqueeze(0)
    emb = model.encode_batch(waveform)
    emb_np = emb.squeeze().detach().cpu().numpy()
    if emb_np.ndim == 1:
        emb_np = emb_np.reshape(1, -1)
    return emb_np


def extract_embedding_from_bytes(
    audio_bytes: bytes, filename: str = "audio"
) -> Tuple[np.ndarray, str]:
    """Extract embedding from raw bytes. Returns (embedding, temp_path)."""
    wav_path = convert_audio_to_wav(audio_bytes, filename)
    return extract_embedding(wav_path), wav_path


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------

def verify_voice(
    embedding1: np.ndarray,
    embedding2: np.ndarray,
    threshold: float = 0.75,
) -> Tuple[bool, float]:
    """Cosine-distance speaker verification. Returns (is_match, distance)."""
    if embedding1.ndim == 1:
        embedding1 = embedding1.reshape(1, -1)
    if embedding2.ndim == 1:
        embedding2 = embedding2.reshape(1, -1)

    distance = float(cdist(embedding1, embedding2, metric="cosine")[0][0])
    is_match = distance < threshold
    logger.debug(f"Voice verify: dist={distance:.4f} thr={threshold} match={is_match}")
    return bool(is_match), distance


# ---------------------------------------------------------------------------
# Cleanup
# ---------------------------------------------------------------------------

def cleanup_temp_file(path: str) -> None:
    try:
        if path and os.path.exists(path):
            os.remove(path)
    except Exception as e:
        logger.warning(f"Cleanup failed for {path}: {e}")

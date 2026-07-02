"""
Multilingual Indian language NLP pipeline for voice commands.

Two-stage pipeline:
  audio bytes
    → faster-whisper/medium (CTranslate2, int8, CPU)  — transcribe + auto-detect language
    → IndicTrans2-dist-200M (Indic→English)           — only when language != "en"
    → returns (english_text, detected_iso_language)

OTP routes are NOT affected; they use the existing Google STT in otp.py.
"""
import asyncio
import os
import re
import tempfile
from typing import Optional, Tuple

import torch
from loguru import logger
from pydub import AudioSegment

from app.config import get_settings

settings = get_settings()

# ---------------------------------------------------------------------------
# Language mappings
# ---------------------------------------------------------------------------

# Whisper ISO 639-1 codes → IndicTrans2 Flores-200 codes for the 10 supported languages
WHISPER_TO_FLORES: dict[str, str] = {
    "hi": "hin_Deva",
    "ta": "tam_Taml",
    "te": "tel_Telu",
    "bn": "ben_Beng",
    "mr": "mar_Deva",
    "gu": "guj_Gujr",
    "kn": "kan_Knda",
    "ml": "mal_Mlym",
    "pa": "pan_Guru",
    "ur": "urd_Arab",
}

SUPPORTED_INDIC_LANGS: frozenset[str] = frozenset(WHISPER_TO_FLORES.keys())

# Unicode block ranges for Indic script detection (used in the /intent text endpoint)
_SCRIPT_RANGES: list[Tuple[str, int, int]] = [
    ("hi",  0x0900, 0x097F),  # Devanagari — Hindi / Marathi (same script)
    ("bn",  0x0980, 0x09FF),  # Bengali
    ("pa",  0x0A00, 0x0A7F),  # Gurmukhi — Punjabi
    ("gu",  0x0A80, 0x0AFF),  # Gujarati
    ("ta",  0x0B80, 0x0BFF),  # Tamil
    ("te",  0x0C00, 0x0C7F),  # Telugu
    ("kn",  0x0C80, 0x0CFF),  # Kannada
    ("ml",  0x0D00, 0x0D7F),  # Malayalam
    ("ur",  0x0600, 0x06FF),  # Arabic — Urdu
]

# ---------------------------------------------------------------------------
# Lazy-loaded model singletons
# ---------------------------------------------------------------------------

_asr_model = None
_trans_model = None
_trans_tokenizer = None
_indic_processor = None


def _get_asr():
    global _asr_model
    if _asr_model is None:
        from faster_whisper import WhisperModel
        logger.info(f"Loading faster-whisper ({settings.WHISPER_MODEL_SIZE}, {settings.WHISPER_COMPUTE_TYPE}) …")
        _asr_model = WhisperModel(
            settings.WHISPER_MODEL_SIZE,
            device="cpu",
            compute_type=settings.WHISPER_COMPUTE_TYPE,
            download_root=settings.NLP_MODEL_CACHE_DIR,
        )
        logger.info("faster-whisper ready")
    return _asr_model


def _get_translator():
    global _trans_model, _trans_tokenizer, _indic_processor
    if _trans_model is None:
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
        from IndicTransToolkit.processor import IndicProcessor

        model_name = settings.INDIC_TRANS_MODEL
        logger.info(f"Loading IndicTrans2 ({model_name}) …")
        _trans_tokenizer = AutoTokenizer.from_pretrained(
            model_name,
            trust_remote_code=True,
            cache_dir=settings.NLP_MODEL_CACHE_DIR,
        )
        _trans_model = AutoModelForSeq2SeqLM.from_pretrained(
            model_name,
            trust_remote_code=True,
            torch_dtype=torch.float32,
            cache_dir=settings.NLP_MODEL_CACHE_DIR,
        )
        _trans_model.eval()
        _indic_processor = IndicProcessor(inference=True)
        logger.info("IndicTrans2 ready")
    return _trans_model, _trans_tokenizer, _indic_processor


# ---------------------------------------------------------------------------
# Core sync functions (run in thread pool to avoid blocking the event loop)
# ---------------------------------------------------------------------------

def _transcribe_wav(wav_path: str) -> Tuple[str, str]:
    """Transcribe a 16 kHz mono WAV. Returns (native_text, iso_language)."""
    model = _get_asr()
    segments, info = model.transcribe(
        wav_path,
        beam_size=1,     # fastest on CPU
        language=None,   # auto-detect
        vad_filter=True, # skip silence
    )
    text = " ".join(seg.text.strip() for seg in segments).strip()
    lang = info.language or "en"
    logger.info(
        f"ASR: lang={lang} (p={info.language_probability:.2f}) "
        f"text='{text[:80]}'"
    )
    return text, lang


def _translate_sync(text: str, src_flores: str) -> str:
    """Translate one sentence from src_flores script to English (sync)."""
    model, tokenizer, ip = _get_translator()
    batch = ip.preprocess_batch([text], src_lang=src_flores, tgt_lang="eng_Latn")
    inputs = tokenizer(
        batch,
        truncation=True,
        padding="longest",
        return_tensors="pt",
        return_attention_mask=True,
    )
    with torch.no_grad():
        generated = model.generate(
            **inputs,
            use_cache=True,
            min_length=0,
            max_length=256,
            num_beams=1,           # fastest on CPU
            num_return_sequences=1,
        )
    decoded = tokenizer.batch_decode(
        generated.tolist(),
        skip_special_tokens=True,
        clean_up_tokenization_spaces=True,
    )
    result = ip.postprocess_batch(decoded, lang="eng_Latn")
    translated = result[0] if result else text
    logger.info(f"Translated ({src_flores}→eng): '{translated[:80]}'")
    return translated


# ---------------------------------------------------------------------------
# Public async API
# ---------------------------------------------------------------------------

async def transcribe_and_translate(audio_bytes: bytes) -> Tuple[str, str]:
    """
    Full multilingual pipeline.

    Returns (english_text, detected_iso_language).
    If the detected language is English or unsupported, skips translation
    and returns the original transcription as-is.
    """
    loop = asyncio.get_running_loop()

    tmp_path: Optional[str] = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            f.write(audio_bytes)
            tmp_path = f.name

        # Normalise to 16 kHz mono WAV (same as existing OTP pipeline)
        seg = AudioSegment.from_file(tmp_path)
        seg = seg.set_frame_rate(16000).set_channels(1)
        seg.export(tmp_path, format="wav")

        native_text, iso_lang = await loop.run_in_executor(None, _transcribe_wav, tmp_path)
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)

    if not native_text:
        return "", iso_lang

    # English or unsupported language — no translation needed
    if iso_lang == "en" or iso_lang not in SUPPORTED_INDIC_LANGS:
        return native_text, iso_lang

    flores_src = WHISPER_TO_FLORES[iso_lang]
    english_text = await loop.run_in_executor(None, _translate_sync, native_text, flores_src)
    return english_text, iso_lang


async def translate_text_to_english(text: str, src_lang_iso: str) -> str:
    """
    Translate plain text to English (used by the /intent text endpoint).
    No-op if src_lang_iso is 'en' or unsupported.
    """
    if src_lang_iso == "en" or src_lang_iso not in SUPPORTED_INDIC_LANGS:
        return text
    flores_src = WHISPER_TO_FLORES[src_lang_iso]
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, _translate_sync, text, flores_src)


def detect_script_language(text: str) -> Optional[str]:
    """
    Heuristic language detection from Indic Unicode script ranges.
    Returns an ISO 639-1 code if an Indic script is found, else None.
    Used only for the /intent text endpoint where no audio is present.
    """
    for lang, start, end in _SCRIPT_RANGES:
        if any(start <= ord(c) <= end for c in text):
            return lang
    return None


def warm_up_pipeline() -> None:
    """
    Pre-load both models during application startup.
    Errors are logged but do not prevent the service from starting;
    models will be loaded lazily on the first voice-command request.
    """
    try:
        _get_asr()
        _get_translator()
        logger.info("Indic pipeline warmed up")
    except Exception as exc:
        logger.warning(
            f"Indic pipeline warm-up failed (will retry on first request): {exc}"
        )

"""
Banking Service — OTP generation, verification, and speech transcription.
"""
import random
import time
import tempfile
import os
from typing import Tuple
from difflib import SequenceMatcher

import speech_recognition as sr
from pydub import AudioSegment
from loguru import logger

from app.config import get_settings
from app.db.redis_client import store_otp, get_otp, delete_otp

settings = get_settings()

NUMBER_WORDS = {
    "0": "zero", "1": "one", "2": "two", "3": "three", "4": "four",
    "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "nine",
}
WORD_TO_NUMBER = {v: k for k, v in NUMBER_WORDS.items()}


def generate_otp(length: int = 4) -> Tuple[str, str]:
    """Return (digits, spoken_text) e.g. ('5271', 'five two seven one')."""
    digits = "".join(random.choices("0123456789", k=length))
    words = " ".join(NUMBER_WORDS[d] for d in digits)
    return digits, words


async def create_and_store_otp(email: str) -> Tuple[str, int]:
    digits, text = generate_otp(settings.OTP_LENGTH)
    await store_otp(email, {"otp_digits": digits, "otp_text": text, "created_at": time.time()})
    logger.info(f"OTP for {email}: {digits}")
    return text, settings.OTP_EXPIRY_SECONDS


async def verify_otp_text(email: str, spoken_text: str) -> Tuple[bool, str]:
    otp_data = await get_otp(email)
    if not otp_data:
        return False, "OTP expired or not found"

    expected_text = otp_data["otp_text"].lower()
    spoken = spoken_text.lower().strip()
    expected_digits = otp_data["otp_digits"]
    spoken_digits = _extract_digits(spoken)

    text_sim = SequenceMatcher(None, expected_text, spoken).ratio()
    digit_sim = SequenceMatcher(None, expected_digits, spoken_digits).ratio() if spoken_digits else 0
    best = max(text_sim, digit_sim)

    logger.debug(f"OTP verify: expected='{expected_text}' spoken='{spoken}' sim={best:.2f}")
    if best >= 0.85:
        return True, "OTP verified"
    return False, f"OTP mismatch (similarity: {best:.2f})"


async def delete_user_otp(email: str) -> bool:
    return await delete_otp(email)


def _extract_digits(text: str) -> str:
    text = text.lower()
    digits = []
    for w in text.split():
        if w in WORD_TO_NUMBER:
            digits.append(WORD_TO_NUMBER[w])
        elif w.isdigit():
            digits.append(w)
    if not digits:
        digits = [c for c in text if c.isdigit()]
    return "".join(digits)


# ── Speech-to-text ──────────────────────────────────────────────────────────

def transcribe_audio(audio_path: str) -> str:
    recognizer = sr.Recognizer()
    if not audio_path.endswith(".wav"):
        seg = AudioSegment.from_file(audio_path)
        wav_path = audio_path.rsplit(".", 1)[0] + ".wav"
        seg.export(wav_path, format="wav")
        audio_path = wav_path
    with sr.AudioFile(audio_path) as source:
        data = recognizer.record(source)
    try:
        return recognizer.recognize_google(data)
    except sr.UnknownValueError:
        logger.warning("Speech not recognized")
        return ""
    except sr.RequestError as e:
        logger.error(f"Speech service error: {e}")
        raise


async def transcribe_audio_bytes(audio_bytes: bytes) -> str:
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        f.write(audio_bytes)
        tmp = f.name
    try:
        seg = AudioSegment.from_file(tmp)
        seg = seg.set_frame_rate(16000).set_channels(1)
        seg.export(tmp, format="wav")
        return transcribe_audio(tmp)
    finally:
        os.unlink(tmp)

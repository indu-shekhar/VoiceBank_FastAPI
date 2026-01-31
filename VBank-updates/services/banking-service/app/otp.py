"""
Banking Service - OTP Generation and Verification with Speech Recognition
"""
import random
import time
from typing import Tuple
from difflib import SequenceMatcher

import speech_recognition as sr
from pydub import AudioSegment
from loguru import logger

from app.config import get_settings
from app.redis_client import store_otp, get_otp, delete_otp

settings = get_settings()

# Number words mapping
NUMBER_WORDS = {
    "0": "zero", "1": "one", "2": "two", "3": "three", "4": "four",
    "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "nine"
}

# Reverse mapping for speech recognition
WORD_TO_NUMBER = {v: k for k, v in NUMBER_WORDS.items()}


def generate_otp(length: int = 4) -> Tuple[str, str]:
    """
    Generate numeric OTP and its spoken text version
    
    Args:
        length: Number of digits (default 4)
        
    Returns:
        Tuple of (otp_digits, otp_text)
        e.g., ("5271", "five two seven one")
    """
    digits = "".join(random.choices("0123456789", k=length))
    words = " ".join(NUMBER_WORDS[d] for d in digits)
    
    return digits, words


async def create_and_store_otp(user_email: str) -> Tuple[str, int]:
    """
    Generate OTP and store in Redis
    
    Returns:
        Tuple of (otp_text, expires_in_seconds)
    """
    otp_digits, otp_text = generate_otp(settings.OTP_LENGTH)
    
    otp_data = {
        "otp_digits": otp_digits,
        "otp_text": otp_text,
        "created_at": time.time()
    }
    
    await store_otp(user_email, otp_data)
    
    logger.info(f"OTP generated for {user_email}: {otp_digits}")
    
    return otp_text, settings.OTP_EXPIRY_SECONDS


async def verify_otp_text(user_email: str, spoken_text: str) -> Tuple[bool, str]:
    """
    Verify if spoken text matches stored OTP
    
    Uses fuzzy matching to account for speech recognition errors
    
    Args:
        user_email: User's email
        spoken_text: Transcribed speech from user
        
    Returns:
        Tuple of (is_match, reason)
    """
    # Get stored OTP
    otp_data = await get_otp(user_email)
    
    if not otp_data:
        return False, "OTP expired or not found"
    
    expected_text = otp_data["otp_text"].lower()
    spoken_text = spoken_text.lower().strip()
    
    # Also try matching digit format
    expected_digits = otp_data["otp_digits"]
    spoken_digits = extract_digits_from_speech(spoken_text)
    
    # Calculate similarity
    text_similarity = SequenceMatcher(None, expected_text, spoken_text).ratio()
    digit_similarity = SequenceMatcher(None, expected_digits, spoken_digits).ratio() if spoken_digits else 0
    
    # Use best match
    best_similarity = max(text_similarity, digit_similarity)
    
    logger.debug(f"OTP verification: expected='{expected_text}', spoken='{spoken_text}', similarity={best_similarity:.2f}")
    
    # Threshold: 85% similarity
    if best_similarity >= 0.85:
        # Note: OTP deletion is now handled by the caller to support retry scenarios
        # where voice verification might fail after OTP text matches
        return True, "OTP verified"
    else:
        return False, f"OTP mismatch (similarity: {best_similarity:.2f})"


async def delete_user_otp(user_email: str) -> bool:
    """
    Delete OTP for a user (call after successful full verification)
    """
    return await delete_otp(user_email)


def extract_digits_from_speech(text: str) -> str:
    """
    Extract digit sequence from spoken text
    
    Handles both word form ("one two three") and digit form ("123")
    """
    text = text.lower()
    digits = []
    
    # Try to extract number words
    words = text.split()
    for word in words:
        if word in WORD_TO_NUMBER:
            digits.append(WORD_TO_NUMBER[word])
        elif word.isdigit():
            digits.append(word)
    
    # If no words found, try to extract digits directly
    if not digits:
        digits = [c for c in text if c.isdigit()]
    
    return "".join(digits)


def transcribe_audio(audio_path: str) -> str:
    """
    Transcribe audio file to text using Google Speech Recognition
    
    Args:
        audio_path: Path to audio file
        
    Returns:
        Transcribed text
    """
    recognizer = sr.Recognizer()
    
    # Convert to WAV if needed
    if not audio_path.endswith(".wav"):
        audio = AudioSegment.from_file(audio_path)
        wav_path = audio_path.rsplit(".", 1)[0] + ".wav"
        audio.export(wav_path, format="wav")
        audio_path = wav_path
    
    with sr.AudioFile(audio_path) as source:
        audio_data = recognizer.record(source)
    
    try:
        text = recognizer.recognize_google(audio_data)
        logger.debug(f"Transcribed: {text}")
        return text
    except sr.UnknownValueError:
        logger.warning("Speech not recognized")
        return ""
    except sr.RequestError as e:
        logger.error(f"Speech recognition service error: {e}")
        raise


async def transcribe_audio_bytes(audio_bytes: bytes) -> str:
    """
    Transcribe audio bytes to text
    
    Args:
        audio_bytes: Raw audio bytes
        
    Returns:
        Transcribed text
    """
    import tempfile
    import os
    
    # Save to temp file
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        f.write(audio_bytes)
        temp_path = f.name
    
    try:
        # Convert to proper format
        audio = AudioSegment.from_file(temp_path)
        audio = audio.set_frame_rate(16000).set_channels(1)
        audio.export(temp_path, format="wav")
        
        return transcribe_audio(temp_path)
    finally:
        os.remove(temp_path)

"""
Face Processor — dlib/face_recognition encoding extraction & Euclidean-distance verification.
"""
import os
import uuid
from pathlib import Path
from typing import Optional, Tuple, List

import numpy as np
import face_recognition
from loguru import logger

from app.config import get_settings

settings = get_settings()


def _ensure_temp_dir() -> Path:
    p = Path(settings.TEMP_DIR)
    p.mkdir(parents=True, exist_ok=True)
    return p


# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------

def extract_face_encoding(image_path: str) -> Optional[np.ndarray]:
    """Return 128-dim face encoding or None when no face found."""
    image = face_recognition.load_image_file(image_path)
    encodings = face_recognition.face_encodings(image)
    if not encodings:
        logger.warning(f"No face detected in {image_path}")
        return None
    if len(encodings) > 1:
        logger.warning(f"Multiple faces in {image_path} — using first")
    return encodings[0]


def extract_face_encoding_from_bytes(
    image_bytes: bytes, filename: str = "face.jpg"
) -> Tuple[Optional[np.ndarray], str]:
    """Write bytes to temp, extract encoding. Returns (encoding, temp_path)."""
    tmp = _ensure_temp_dir()
    ext = Path(filename).suffix or ".jpg"
    temp_path = tmp / f"{uuid.uuid4().hex[:8]}_face{ext}"
    temp_path.write_bytes(image_bytes)
    try:
        enc = extract_face_encoding(str(temp_path))
        return enc, str(temp_path)
    except Exception:
        cleanup_temp_file(str(temp_path))
        raise


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------

def verify_face(
    encoding1: np.ndarray, encoding2: np.ndarray, tolerance: float = 0.6
) -> Tuple[bool, float]:
    """Euclidean distance face verification. Returns (is_match, distance)."""
    if encoding1.ndim > 1:
        encoding1 = encoding1.flatten()
    if encoding2.ndim > 1:
        encoding2 = encoding2.flatten()
    distance = float(np.linalg.norm(encoding1 - encoding2))
    is_match = bool(face_recognition.compare_faces([encoding1], encoding2, tolerance=tolerance)[0])
    logger.debug(f"Face verify: dist={distance:.4f} tol={tolerance} match={is_match}")
    return is_match, distance


# ---------------------------------------------------------------------------
# Detection
# ---------------------------------------------------------------------------

def detect_faces(image_path: str) -> List[dict]:
    image = face_recognition.load_image_file(image_path)
    locs = face_recognition.face_locations(image)
    return [{"top": t, "right": r, "bottom": b, "left": l} for t, r, b, l in locs]


# ---------------------------------------------------------------------------
# Cleanup
# ---------------------------------------------------------------------------

def cleanup_temp_file(path: str) -> None:
    try:
        if path and os.path.exists(path):
            os.remove(path)
    except Exception as e:
        logger.warning(f"Cleanup failed for {path}: {e}")

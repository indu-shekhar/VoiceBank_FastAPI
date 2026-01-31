"""
Face Authentication Service - Core Embedding and Verification Logic
"""
import os
import uuid
from pathlib import Path
from typing import Optional, Tuple, List

import numpy as np
import face_recognition
from loguru import logger


def extract_face_encoding(image_path: str) -> Optional[np.ndarray]:
    """
    Extract 128-dimensional face encoding from image file
    
    Args:
        image_path: Path to image file
        
    Returns:
        numpy array of shape (128,) containing face encoding, or None if no face found
    """
    try:
        # Load image
        image = face_recognition.load_image_file(image_path)
        
        # Find face encodings
        face_encodings = face_recognition.face_encodings(image)
        
        if not face_encodings:
            logger.warning(f"No face found in {image_path}")
            return None
        
        if len(face_encodings) > 1:
            logger.warning(f"Multiple faces found in {image_path}, using first face")
        
        return face_encodings[0]
        
    except Exception as e:
        logger.error(f"Face encoding extraction failed: {e}")
        raise


def extract_face_encoding_from_bytes(image_bytes: bytes, filename: str = "face.jpg") -> Tuple[Optional[np.ndarray], str]:
    """
    Extract face encoding from raw image bytes
    
    Args:
        image_bytes: Raw image bytes
        filename: Original filename for format detection
        
    Returns:
        Tuple of (encoding array or None, temp file path for cleanup)
    """
    # Create temp directory if not exists
    temp_dir = Path("/tmp/face-auth")
    temp_dir.mkdir(parents=True, exist_ok=True)
    
    # Generate unique filename
    unique_id = str(uuid.uuid4())[:8]
    ext = Path(filename).suffix if filename else ".jpg"
    temp_path = temp_dir / f"{unique_id}_face{ext}"
    
    # Write image bytes
    with open(temp_path, "wb") as f:
        f.write(image_bytes)
    
    try:
        encoding = extract_face_encoding(str(temp_path))
        return encoding, str(temp_path)
    except Exception as e:
        cleanup_temp_file(str(temp_path))
        raise


def verify_face(
    encoding1: np.ndarray,
    encoding2: np.ndarray,
    tolerance: float = 0.6
) -> Tuple[bool, float]:
    """
    Verify if two face encodings belong to the same person
    
    Args:
        encoding1: First face encoding (128,)
        encoding2: Second face encoding (128,)
        tolerance: Maximum distance for match (default 0.6)
        
    Returns:
        Tuple of (is_match: bool, distance: float)
    """
    # Ensure proper shape
    if encoding1.ndim > 1:
        encoding1 = encoding1.flatten()
    if encoding2.ndim > 1:
        encoding2 = encoding2.flatten()
    
    # Calculate Euclidean distance
    distance = np.linalg.norm(encoding1 - encoding2)
    
    # Also use face_recognition's compare function for consistency
    is_match = face_recognition.compare_faces([encoding1], encoding2, tolerance=tolerance)[0]
    
    logger.debug(f"Face verification: distance={distance:.4f}, tolerance={tolerance}, match={is_match}")
    
    # Convert numpy bool to Python bool for JSON serialization
    return bool(is_match), float(distance)


def detect_faces(image_path: str) -> List[dict]:
    """
    Detect all faces in an image and return their locations
    
    Args:
        image_path: Path to image file
        
    Returns:
        List of face location dicts with top, right, bottom, left coordinates
    """
    try:
        image = face_recognition.load_image_file(image_path)
        face_locations = face_recognition.face_locations(image)
        
        return [
            {
                "top": loc[0],
                "right": loc[1],
                "bottom": loc[2],
                "left": loc[3]
            }
            for loc in face_locations
        ]
    except Exception as e:
        logger.error(f"Face detection failed: {e}")
        raise


def cleanup_temp_file(file_path: str) -> None:
    """Remove temporary image file"""
    try:
        if file_path and os.path.exists(file_path):
            os.remove(file_path)
    except Exception as e:
        logger.warning(f"Failed to cleanup temp file {file_path}: {e}")

"""
Voice Authentication Service - Core Embedding and Verification Logic
Uses SpeechBrain directly for ECAPA-TDNN speaker embeddings
"""
import os
import uuid
import warnings
from pathlib import Path
from typing import Optional, Tuple

import numpy as np
import torch
import soundfile as sf
from scipy.spatial.distance import cdist
from scipy import signal
from loguru import logger

# Patch torchaudio before SpeechBrain imports it
# SpeechBrain uses torchaudio internally for some operations
try:
    import torchaudio
    if not hasattr(torchaudio, 'list_audio_backends'):
        def _list_audio_backends():
            return ['soundfile', 'sox']
        torchaudio.list_audio_backends = _list_audio_backends
except ImportError:
    pass

# Lazy loading of heavy models
_embedding_model = None


def get_embedding_model():
    """Lazy load the SpeechBrain ECAPA-TDNN speaker embedding model"""
    global _embedding_model
    
    if _embedding_model is None:
        from speechbrain.inference.speaker import SpeakerRecognition
        
        # Suppress deprecation warnings from huggingface_hub
        warnings.filterwarnings("ignore", message=".*use_auth_token.*")
        warnings.filterwarnings("ignore", category=FutureWarning)
        
        logger.info("Loading SpeechBrain ECAPA-TDNN speaker embedding model...")
        
        try:
            # Load the pre-trained ECAPA-TDNN model using SpeakerRecognition
            _embedding_model = SpeakerRecognition.from_hparams(
                source="speechbrain/spkrec-ecapa-voxceleb",
                savedir="/tmp/speechbrain_models/spkrec-ecapa-voxceleb",
                run_opts={"device": "cpu"}
            )
            logger.info("Speaker embedding model loaded successfully")
        except Exception as e:
            logger.error(f"Failed to load SpeechBrain model: {e}")
            raise
    
    return _embedding_model


def convert_audio_to_wav(audio_bytes: bytes, original_filename: str = "audio") -> str:
    """
    Convert audio bytes to 16kHz mono WAV format
    Returns path to converted file
    """
    from pydub import AudioSegment
    
    # Create temp directory if not exists
    temp_dir = Path("/tmp/voice-auth")
    temp_dir.mkdir(parents=True, exist_ok=True)
    
    # Generate unique filename
    unique_id = str(uuid.uuid4())[:8]
    input_path = temp_dir / f"{unique_id}_input"
    output_path = temp_dir / f"{unique_id}_output.wav"
    
    # Write input bytes
    with open(input_path, "wb") as f:
        f.write(audio_bytes)
    
    try:
        # Detect format and convert
        audio = AudioSegment.from_file(str(input_path))
        
        # Convert to 16kHz mono
        audio = audio.set_frame_rate(16000).set_channels(1)
        
        # Export as WAV
        audio.export(str(output_path), format="wav")
        
        # Cleanup input
        os.remove(input_path)
        
        return str(output_path)
    except Exception as e:
        logger.error(f"Audio conversion failed: {e}")
        if input_path.exists():
            os.remove(input_path)
        raise


def extract_embedding(audio_path: str) -> np.ndarray:
    """
    Extract 192-dimensional speaker embedding from audio file
    
    Args:
        audio_path: Path to WAV audio file
        
    Returns:
        numpy array of shape (1, 192) containing speaker embedding
    """
    model = get_embedding_model()
    
    try:
        # Load audio using soundfile (avoids torchcodec dependency)
        audio_data, sample_rate = sf.read(audio_path)
        
        # Convert to mono if stereo
        if len(audio_data.shape) > 1:
            audio_data = np.mean(audio_data, axis=1)
        
        # Resample to 16kHz if needed
        if sample_rate != 16000:
            num_samples = int(len(audio_data) * 16000 / sample_rate)
            audio_data = signal.resample(audio_data, num_samples)
            sample_rate = 16000
        
        # Convert to torch tensor with correct shape (1, num_samples)
        waveform = torch.tensor(audio_data, dtype=torch.float32).unsqueeze(0)
        
        # Extract embedding using SpeechBrain
        embedding = model.encode_batch(waveform)
        
        # Convert to numpy and reshape
        embedding_np = embedding.squeeze().detach().cpu().numpy()
        
        # Ensure proper shape (1, 192)
        if embedding_np.ndim == 1:
            embedding_np = embedding_np.reshape(1, -1)
        
        return embedding_np
        
    except Exception as e:
        logger.error(f"Embedding extraction failed: {e}")
        raise


def extract_embedding_from_bytes(audio_bytes: bytes, filename: str = "audio") -> Tuple[np.ndarray, str]:
    """
    Extract embedding from raw audio bytes
    
    Returns:
        Tuple of (embedding array, temp file path for cleanup)
    """
    wav_path = convert_audio_to_wav(audio_bytes, filename)
    embedding = extract_embedding(wav_path)
    return embedding, wav_path


def verify_voice(
    embedding1: np.ndarray,
    embedding2: np.ndarray,
    threshold: float = 0.8
) -> Tuple[bool, float]:
    """
    Verify if two voice embeddings belong to the same speaker
    
    Args:
        embedding1: First speaker embedding (1, 192)
        embedding2: Second speaker embedding (1, 192)
        threshold: Maximum cosine distance for match (default 0.8)
        
    Returns:
        Tuple of (is_match: bool, distance: float)
    """
    # Ensure proper shape
    if embedding1.ndim == 1:
        embedding1 = embedding1.reshape(1, -1)
    if embedding2.ndim == 1:
        embedding2 = embedding2.reshape(1, -1)
    
    # Calculate cosine distance
    distance = cdist(embedding1, embedding2, metric="cosine")[0][0]
    
    is_match = distance < threshold
    
    logger.debug(f"Voice verification: distance={distance:.4f}, threshold={threshold}, match={is_match}")
    
    # Convert numpy bool to Python bool for JSON serialization
    return bool(is_match), float(distance)


def cleanup_temp_file(file_path: str) -> None:
    """Remove temporary audio file"""
    try:
        if file_path and os.path.exists(file_path):
            os.remove(file_path)
    except Exception as e:
        logger.warning(f"Failed to cleanup temp file {file_path}: {e}")

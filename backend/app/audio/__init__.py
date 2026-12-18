"""Audio package: strictly in-memory processing with zero raw audio persistence."""

from app.audio.buffer import BoundedAudioBuffer
from app.audio.echo_detector import EchoDuplicateDetector
from app.audio.health import AudioHealthMonitor
from app.audio.normalizer import AudioNormalizer, NormalizedAudioFrame
from app.audio.pipeline import SessionAudioPipeline

__all__ = [
    "AudioHealthMonitor",
    "AudioNormalizer",
    "BoundedAudioBuffer",
    "EchoDuplicateDetector",
    "NormalizedAudioFrame",
    "SessionAudioPipeline",
]

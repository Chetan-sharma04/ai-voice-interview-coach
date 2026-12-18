"""Audio format normalization, resampling, and energy/VAD metrics."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


@dataclass
class NormalizedAudioFrame:
    source: str
    timestamp_ms: int
    sample_rate: int
    samples: np.ndarray  # float32 mono [-1.0, 1.0]
    duration_ms: int
    rms_db: float
    peak_db: float
    clipping: bool
    is_speech: bool


class AudioNormalizer:
    """Normalize PCM16/float32 audio chunks into 16kHz mono float32 frames."""

    def __init__(self, target_sample_rate: int = 16000, speech_threshold_db: float = -42.0) -> None:
        self.target_sample_rate = target_sample_rate
        self.speech_threshold_db = speech_threshold_db

    def normalize(
        self,
        raw_bytes: bytes,
        *,
        source: str,
        timestamp_ms: int,
        sample_rate: int = 16000,
        channels: int = 1,
        sample_format: str = "pcm_s16le",
    ) -> NormalizedAudioFrame:
        if not raw_bytes:
            empty = np.zeros(0, dtype=np.float32)
            return NormalizedAudioFrame(
                source=source,
                timestamp_ms=timestamp_ms,
                sample_rate=self.target_sample_rate,
                samples=empty,
                duration_ms=0,
                rms_db=-96.0,
                peak_db=-96.0,
                clipping=False,
                is_speech=False,
            )

        if sample_format == "pcm_f32le":
            usable_len = (len(raw_bytes) // 4) * 4
            arr = np.frombuffer(raw_bytes[:usable_len], dtype="<f4").astype(np.float32)
        else:
            usable_len = (len(raw_bytes) // 2) * 2
            arr = np.frombuffer(raw_bytes[:usable_len], dtype="<i2").astype(np.float32) / 32768.0

        if channels > 1 and len(arr) >= channels:
            trim = (len(arr) // channels) * channels
            arr = arr[:trim].reshape(-1, channels).mean(axis=1)

        # Remove DC offset
        if len(arr) > 0:
            arr = arr - float(np.mean(arr))

        # Resample linearly if sample rate differs from target
        if sample_rate > 0 and sample_rate != self.target_sample_rate and len(arr) > 1:
            target_len = max(1, int(round(len(arr) * (self.target_sample_rate / sample_rate))))
            x_old = np.linspace(0.0, 1.0, num=len(arr), endpoint=False)
            x_new = np.linspace(0.0, 1.0, num=target_len, endpoint=False)
            arr = np.interp(x_new, x_old, arr).astype(np.float32)

        peak = float(np.max(np.abs(arr))) if len(arr) else 0.0
        rms = float(np.sqrt(np.mean(np.square(arr)))) if len(arr) else 0.0
        rms_db = 20.0 * math.log10(max(rms, 1e-5))
        peak_db = 20.0 * math.log10(max(peak, 1e-5))
        clipping = peak >= 0.99
        is_speech = rms_db >= self.speech_threshold_db
        duration_ms = int((len(arr) / self.target_sample_rate) * 1000)

        return NormalizedAudioFrame(
            source=source,
            timestamp_ms=timestamp_ms,
            sample_rate=self.target_sample_rate,
            samples=np.clip(arr, -1.0, 1.0).astype(np.float32),
            duration_ms=duration_ms,
            rms_db=round(rms_db, 2),
            peak_db=round(peak_db, 2),
            clipping=clipping,
            is_speech=is_speech,
        )

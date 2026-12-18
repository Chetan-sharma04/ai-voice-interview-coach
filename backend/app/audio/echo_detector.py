"""Acoustic echo and duplicate-audio detection across system audio and microphone."""

from __future__ import annotations

import hashlib
from collections import deque

import numpy as np


class EchoDuplicateDetector:
    """Detects duplicate frames and speaker-bleed echo from system_audio into microphone."""

    def __init__(
        self,
        sample_rate: int = 16000,
        similarity_threshold: float = 0.72,
        reference_window_seconds: float = 1.0,
    ) -> None:
        self.sample_rate = sample_rate
        self.similarity_threshold = similarity_threshold
        self.max_ref_samples = int(sample_rate * reference_window_seconds)
        self._sys_ref = np.zeros(0, dtype=np.float32)
        self._recent_hashes: dict[str, deque[str]] = {
            "microphone": deque(maxlen=64),
            "system_audio": deque(maxlen=64),
        }

    def record_system_audio(self, samples: np.ndarray) -> None:
        """Keep a tiny rolling in-memory reference window for echo comparison only."""
        if len(samples) == 0:
            return
        combined = np.concatenate([self._sys_ref, samples]) if len(self._sys_ref) else samples.copy()
        if len(combined) > self.max_ref_samples:
            combined = combined[-self.max_ref_samples :]
        self._sys_ref = combined

    def is_duplicate_frame(self, source: str, samples: np.ndarray) -> bool:
        """Detect identical consecutive/replayed PCM frames on the same channel."""
        if len(samples) == 0:
            return False
        energy = float(np.mean(np.square(samples)))
        # Ignore silent frames for duplicate hashing
        if energy < 1e-8:
            return False
        quantized = (np.clip(samples, -1.0, 1.0) * 1000).astype(np.int16).tobytes()
        digest = hashlib.blake2b(quantized, digest_size=16).hexdigest()
        history = self._recent_hashes.setdefault(source, deque(maxlen=64))
        if digest in history:
            return True
        history.append(digest)
        return False

    def is_echo_from_system(self, mic_samples: np.ndarray) -> tuple[bool, float]:
        """Return (is_echo, max_correlation) when microphone audio mirrors recent system audio."""
        if len(mic_samples) < 160 or len(self._sys_ref) < len(mic_samples):
            return False, 0.0

        mic_norm = float(np.linalg.norm(mic_samples))
        if mic_norm < 1e-4:
            return False, 0.0

        # Search up to 250ms acoustic echo lag across recent system audio reference
        ref = self._sys_ref
        n = len(mic_samples)
        max_lag_samples = min(len(ref) - n, int(0.25 * self.sample_rate))
        if max_lag_samples < 0:
            return False, 0.0

        mic_zero = mic_samples - float(np.mean(mic_samples))
        mic_std_norm = float(np.linalg.norm(mic_zero))
        if mic_std_norm < 1e-5:
            return False, 0.0

        best_corr = 0.0
        # Coarse stride of 16 samples (1ms) then fine local check for fast CPU efficiency
        start_base = max(0, len(ref) - n - max_lag_samples)
        best_offset = start_base
        for offset in range(start_base, len(ref) - n + 1, 16):
            window = ref[offset : offset + n]
            w_zero = window - float(np.mean(window))
            w_norm = float(np.linalg.norm(w_zero))
            if w_norm < 1e-5:
                continue
            corr = abs(float(np.dot(mic_zero, w_zero)) / (mic_std_norm * w_norm))
            if corr > best_corr:
                best_corr = corr
                best_offset = offset

        fine_start = max(start_base, best_offset - 15)
        fine_end = min(len(ref) - n, best_offset + 15)
        for offset in range(fine_start, fine_end + 1):
            window = ref[offset : offset + n]
            w_zero = window - float(np.mean(window))
            w_norm = float(np.linalg.norm(w_zero))
            if w_norm < 1e-5:
                continue
            corr = abs(float(np.dot(mic_zero, w_zero)) / (mic_std_norm * w_norm))
            if corr > best_corr:
                best_corr = corr

        return best_corr >= self.similarity_threshold, round(best_corr, 4)

    def clear(self) -> None:
        self._sys_ref.fill(0.0)
        self._sys_ref = np.zeros(0, dtype=np.float32)
        for h in self._recent_hashes.values():
            h.clear()

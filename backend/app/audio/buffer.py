"""Strictly bounded in-memory audio ring buffer. Never writes audio to disk."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np


@dataclass
class BufferedSegment:
    samples: np.ndarray  # float32 mono normalized [-1.0, 1.0]
    timestamp_ms: int
    duration_ms: int
    rms_db: float
    is_speech: bool


class BoundedAudioBuffer:
    """Memory-capped ring buffer for normalized mono audio chunks.

    Enforces strict sample and byte ceilings in RAM and zeroes/drops
    oldest chunks when full. Never persists raw audio to disk.
    """

    def __init__(self, sample_rate: int = 16000, max_seconds: int = 8) -> None:
        self.sample_rate = sample_rate
        self.max_seconds = max(1, max_seconds)
        self.max_samples = self.sample_rate * self.max_seconds
        self._chunks: deque[BufferedSegment] = deque()
        self._current_samples = 0
        self.dropped_chunks = 0

    @property
    def fill_pct(self) -> float:
        if self.max_samples == 0:
            return 0.0
        return round(min(100.0, (self._current_samples / self.max_samples) * 100.0), 2)

    @property
    def total_samples(self) -> int:
        return self._current_samples

    @property
    def duration_ms(self) -> int:
        return int((self._current_samples / self.sample_rate) * 1000)

    def push(self, segment: BufferedSegment) -> None:
        n = len(segment.samples)
        if n == 0:
            return
        # If a single incoming chunk exceeds max capacity, keep only its trailing tail
        if n > self.max_samples:
            trimmed = segment.samples[-self.max_samples :].copy()
            segment = BufferedSegment(
                samples=trimmed,
                timestamp_ms=segment.timestamp_ms,
                duration_ms=int((len(trimmed) / self.sample_rate) * 1000),
                rms_db=segment.rms_db,
                is_speech=segment.is_speech,
            )
            n = len(trimmed)

        while self._current_samples + n > self.max_samples and self._chunks:
            evicted = self._chunks.popleft()
            self._current_samples -= len(evicted.samples)
            # Explicitly zero buffer memory before discarding
            evicted.samples.fill(0.0)
            self.dropped_chunks += 1

        self._chunks.append(segment)
        self._current_samples += n

    def drain_pcm16(self) -> tuple[bytes, int, int]:
        """Concatenate buffered audio into PCM16 bytes and immediately discard buffers."""
        if not self._chunks:
            return b"", 0, 0
        start_ms = self._chunks[0].timestamp_ms
        last = self._chunks[-1]
        end_ms = last.timestamp_ms + last.duration_ms
        arrays = [chunk.samples for chunk in self._chunks]
        combined = np.concatenate(arrays) if len(arrays) > 1 else arrays[0]
        clipped = np.clip(combined, -1.0, 1.0)
        pcm16 = (clipped * 32767.0).astype("<i2").tobytes()
        self.clear()
        return pcm16, start_ms, end_ms

    def snapshot_float32(self) -> tuple[np.ndarray, int, int]:
        """Return a copy of current buffered audio for partial STT without draining."""
        if not self._chunks:
            return np.zeros(0, dtype=np.float32), 0, 0
        start_ms = self._chunks[0].timestamp_ms
        last = self._chunks[-1]
        end_ms = last.timestamp_ms + last.duration_ms
        arrays = [chunk.samples for chunk in self._chunks]
        combined = np.concatenate(arrays).copy() if len(arrays) > 1 else arrays[0].copy()
        return combined, start_ms, end_ms

    def clear(self) -> None:
        """Zero and discard all held audio samples immediately."""
        while self._chunks:
            seg = self._chunks.popleft()
            seg.samples.fill(0.0)
        self._current_samples = 0

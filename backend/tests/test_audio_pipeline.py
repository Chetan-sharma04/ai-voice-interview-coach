"""Tests for in-memory audio buffering, normalization, echo/duplicate detection, and zero disk persistence."""

from __future__ import annotations

import base64
import math

import numpy as np
from app.audio.buffer import BoundedAudioBuffer, BufferedSegment
from app.audio.echo_detector import EchoDuplicateDetector
from app.audio.normalizer import AudioNormalizer
from app.audio.pipeline import SessionAudioPipeline
from app.config import settings


def _sine_pcm16(freq: float = 440.0, sample_rate: int = 16000, duration_s: float = 0.1, amp: float = 0.4) -> bytes:
    n = int(sample_rate * duration_s)
    t = np.arange(n, dtype=np.float32) / sample_rate
    wave = (amp * np.sin(2.0 * math.pi * freq * t)).astype(np.float32)
    return (wave * 32767.0).astype("<i2").tobytes()


def test_bounded_buffer_memory_limit_and_discard() -> None:
    buf = BoundedAudioBuffer(sample_rate=16000, max_seconds=2)
    chunk_samples = np.ones(16000, dtype=np.float32) * 0.25  # 1s
    for i in range(4):
        buf.push(
            BufferedSegment(
                samples=chunk_samples.copy(),
                timestamp_ms=i * 1000,
                duration_ms=1000,
                rms_db=-12.0,
                is_speech=True,
            )
        )
    assert buf.total_samples <= 32000
    assert buf.dropped_chunks == 2
    pcm, _, _ = buf.drain_pcm16()
    assert len(pcm) == 32000 * 2
    assert buf.total_samples == 0


def test_audio_normalizer_resampling_and_stereo_downmix() -> None:
    normalizer = AudioNormalizer(target_sample_rate=16000)
    # 48kHz stereo 100ms
    n = 4800
    t = np.arange(n, dtype=np.float32) / 48000.0
    mono = 0.3 * np.sin(2.0 * math.pi * 440.0 * t)
    stereo = np.stack([mono, mono], axis=1).reshape(-1)
    pcm16 = (stereo * 32767.0).astype("<i2").tobytes()

    frame = normalizer.normalize(
        pcm16,
        source="system_audio",
        timestamp_ms=100,
        sample_rate=48000,
        channels=2,
    )
    assert frame.sample_rate == 16000
    assert len(frame.samples) == 1600
    assert frame.is_speech is True
    assert frame.clipping is False


def test_ambient_noise_below_vad_threshold_is_not_speech() -> None:
    normalizer = AudioNormalizer(target_sample_rate=16000)
    # ~-44 dBFS ambient room noise
    pcm = _sine_pcm16(freq=120.0, duration_s=0.1, amp=0.008)
    frame = normalizer.normalize(pcm, source="microphone", timestamp_ms=100)
    assert frame.rms_db < -34.0
    assert frame.is_speech is False


def test_echo_and_duplicate_detection() -> None:
    detector = EchoDuplicateDetector(sample_rate=16000, similarity_threshold=0.7)
    n = 1600
    t = np.arange(n, dtype=np.float32) / 16000.0
    sys_wave = (0.5 * np.sin(2.0 * math.pi * 520.0 * t)).astype(np.float32)
    detector.record_system_audio(sys_wave)

    # Attenuated mic bleed matching recent system audio
    mic_bleed = sys_wave * 0.35
    is_echo, corr = detector.is_echo_from_system(mic_bleed)
    assert is_echo is True
    assert corr >= 0.7

    # Duplicate frame check
    assert detector.is_duplicate_frame("microphone", sys_wave) is False
    assert detector.is_duplicate_frame("microphone", sys_wave) is True


def test_pipeline_zero_raw_audio_on_disk(isolated_env) -> None:
    pipe = SessionAudioPipeline(sample_rate=16000, max_buffer_seconds=4)
    pcm = _sine_pcm16(freq=350.0, duration_s=0.1)
    b64 = base64.b64encode(pcm).decode("ascii")
    res = pipe.ingest_chunk(
        source="system_audio",
        pcm_b64=b64,
        timestamp_ms=1000,
        device_name="macOS Process Tap",
    )
    assert res.status.active is True
    assert res.status.health == "healthy"
    pipe.close()

    audio_exts = {".wav", ".pcm", ".mp3", ".m4a"}
    files = [
        p
        for p in settings.local_data_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in audio_exts
    ]
    assert files == []

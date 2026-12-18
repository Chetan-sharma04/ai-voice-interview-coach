"""Per-session streaming audio pipeline combining buffer, normalizer, echo & VAD segmentation."""

from __future__ import annotations

import base64
from dataclasses import dataclass

from app.audio.buffer import BoundedAudioBuffer, BufferedSegment
from app.audio.echo_detector import EchoDuplicateDetector
from app.audio.health import AudioHealthMonitor
from app.audio.normalizer import AudioNormalizer
from app.config import settings
from app.schemas.events import AudioStatusPayload


@dataclass
class UtteranceReady:
    source: str
    speaker_label: str
    pcm16_bytes: bytes
    start_ms: int
    end_ms: int
    is_final: bool


@dataclass
class AudioIngestResult:
    status: AudioStatusPayload
    utterances: list[UtteranceReady]
    echo_suppressed: bool = False
    duplicate_dropped: bool = False


class SessionAudioPipeline:
    """Manages independent microphone and system_audio channels with strict memory bounds."""

    def __init__(
        self,
        *,
        sample_rate: int | None = None,
        max_buffer_seconds: int | None = None,
        echo_threshold: float | None = None,
    ) -> None:
        sr = sample_rate or settings.audio_sample_rate
        max_sec = max_buffer_seconds or settings.audio_max_buffer_seconds
        thresh = echo_threshold or settings.audio_echo_similarity_threshold

        self.sample_rate = sr
        self.normalizer = AudioNormalizer(target_sample_rate=sr)
        self.echo_detector = EchoDuplicateDetector(sample_rate=sr, similarity_threshold=thresh)
        self.health = AudioHealthMonitor()
        self.buffers: dict[str, BoundedAudioBuffer] = {
            "microphone": BoundedAudioBuffer(sample_rate=sr, max_seconds=max(16, max_sec)),
            "system_audio": BoundedAudioBuffer(sample_rate=sr, max_seconds=max_sec),
        }
        self._speech_active: dict[str, bool] = {"microphone": False, "system_audio": False}
        self._silence_ms: dict[str, int] = {"microphone": 0, "system_audio": 0}
        self._partial_elapsed_ms: dict[str, int] = {"microphone": 0, "system_audio": 0}
        self._mic_had_speech: bool = False

    def ingest_chunk(
        self,
        *,
        source: str,
        pcm_b64: str,
        timestamp_ms: int,
        sample_rate: int = 16000,
        channels: int = 1,
        sample_format: str = "pcm_s16le",
        device_name: str | None = None,
    ) -> AudioIngestResult:
        if source not in ("microphone", "system_audio"):
            raise ValueError(f"Unsupported audio source: {source}")

        if device_name:
            self.health.set_active(source, True, device_name=device_name)

        raw_bytes = base64.b64decode(pcm_b64)
        frame = self.normalizer.normalize(
            raw_bytes,
            source=source,
            timestamp_ms=timestamp_ms,
            sample_rate=sample_rate,
            channels=channels,
            sample_format=sample_format,
        )

        # Duplicate detection
        if self.echo_detector.is_duplicate_frame(source, frame.samples):
            status = self.health.update(
                source,
                rms_db=frame.rms_db,
                peak_db=frame.peak_db,
                clipping=frame.clipping,
                buffer_fill_pct=self.buffers[source].fill_pct,
                is_speech=False,
                duplicate_dropped=True,
            )
            return AudioIngestResult(status=status, utterances=[], duplicate_dropped=True)

        if source == "system_audio":
            self.echo_detector.record_system_audio(frame.samples)
            echo_suppressed = False
        else:
            echo_suppressed, _corr = self.echo_detector.is_echo_from_system(frame.samples)

        utterances: list[UtteranceReady] = []
        buf = self.buffers[source]
        speaker_label = "interviewer" if source == "system_audio" else "candidate"

        if echo_suppressed:
            status = self.health.update(
                source,
                rms_db=frame.rms_db,
                peak_db=frame.peak_db,
                clipping=frame.clipping,
                buffer_fill_pct=buf.fill_pct,
                is_speech=False,
                echo_suppressed=True,
            )
            return AudioIngestResult(status=status, utterances=[], echo_suppressed=True)

        if source == "microphone":
            # Push-to-talk mode: keep all frames in the bounded mic buffer while recording so
            # brief pauses or soft trailing syllables are never cut off mid-sentence.
            if frame.is_speech:
                self._speech_active[source] = True
                self._mic_had_speech = True
            buf.push(
                BufferedSegment(
                    samples=frame.samples,
                    timestamp_ms=frame.timestamp_ms,
                    duration_ms=frame.duration_ms,
                    rms_db=frame.rms_db,
                    is_speech=frame.is_speech,
                )
            )
            status = self.health.update(
                source,
                rms_db=frame.rms_db,
                peak_db=frame.peak_db,
                clipping=frame.clipping,
                buffer_fill_pct=buf.fill_pct,
                is_speech=frame.is_speech,
            )
            return AudioIngestResult(status=status, utterances=[])

        if frame.is_speech:
            self._speech_active[source] = True
            self._silence_ms[source] = 0
            self._partial_elapsed_ms[source] += frame.duration_ms
            buf.push(
                BufferedSegment(
                    samples=frame.samples,
                    timestamp_ms=frame.timestamp_ms,
                    duration_ms=frame.duration_ms,
                    rms_db=frame.rms_db,
                    is_speech=True,
                )
            )
            # Emit partial update every ~1200ms of active speech
            if self._partial_elapsed_ms[source] >= 1200 and buf.duration_ms >= 500:
                self._partial_elapsed_ms[source] = 0
                snap, s_ms, e_ms = buf.snapshot_float32()
                if len(snap) > 0:
                    pcm16 = (snap * 32767.0).astype("<i2").tobytes()
                    snap.fill(0.0)
                    utterances.append(
                        UtteranceReady(
                            source=source,
                            speaker_label=speaker_label,
                            pcm16_bytes=pcm16,
                            start_ms=s_ms,
                            end_ms=e_ms,
                            is_final=False,
                        )
                    )
            # Force flush when reaching near buffer limit (6.5s)
            if buf.duration_ms >= max(2000, (buf.max_seconds - 1) * 1000):
                pcm16, s_ms, e_ms = buf.drain_pcm16()
                self._speech_active[source] = False
                self._silence_ms[source] = 0
                self._partial_elapsed_ms[source] = 0
                if pcm16:
                    utterances.append(
                        UtteranceReady(
                            source=source,
                            speaker_label=speaker_label,
                            pcm16_bytes=pcm16,
                            start_ms=s_ms,
                            end_ms=e_ms,
                            is_final=True,
                        )
                    )
        elif self._speech_active[source]:
            self._silence_ms[source] += frame.duration_ms
            buf.push(
                BufferedSegment(
                    samples=frame.samples,
                    timestamp_ms=frame.timestamp_ms,
                    duration_ms=frame.duration_ms,
                    rms_db=frame.rms_db,
                    is_speech=False,
                )
            )
            if self._silence_ms[source] >= 750:
                if buf.duration_ms >= 350:
                    pcm16, s_ms, e_ms = buf.drain_pcm16()
                    if pcm16:
                        utterances.append(
                            UtteranceReady(
                                source=source,
                                speaker_label=speaker_label,
                                pcm16_bytes=pcm16,
                                start_ms=s_ms,
                                end_ms=e_ms,
                                is_final=True,
                            )
                        )
                else:
                    buf.clear()
                self._speech_active[source] = False
                self._silence_ms[source] = 0
                self._partial_elapsed_ms[source] = 0

        status = self.health.update(
            source,
            rms_db=frame.rms_db,
            peak_db=frame.peak_db,
            clipping=frame.clipping,
            buffer_fill_pct=buf.fill_pct,
            is_speech=frame.is_speech,
        )
        return AudioIngestResult(status=status, utterances=utterances)

    def flush(self, source: str | None = None, force: bool = False) -> list[UtteranceReady]:
        """Flush any active speech segment and discard buffers."""
        sources = [source] if source else ["microphone", "system_audio"]
        ready: list[UtteranceReady] = []
        for src in sources:
            buf = self.buffers[src]
            if (self._speech_active[src] or force) and buf.duration_ms >= 200:
                if src == "microphone" and force and not self._mic_had_speech:
                    # Also verify peak energy in buffer isn't pure dead room silence (< -46 dBFS)
                    snap, _, _ = buf.snapshot_float32()
                    peak = float(abs(snap).max()) if len(snap) else 0.0
                    snap.fill(0.0)
                    if peak < 0.008:
                        buf.clear()
                        self._speech_active[src] = False
                        self._silence_ms[src] = 0
                        self._partial_elapsed_ms[src] = 0
                        self._mic_had_speech = False
                        continue
                pcm16, s_ms, e_ms = buf.drain_pcm16()
                if pcm16:
                    ready.append(
                        UtteranceReady(
                            source=src,
                            speaker_label="interviewer" if src == "system_audio" else "candidate",
                            pcm16_bytes=pcm16,
                            start_ms=s_ms,
                            end_ms=e_ms,
                            is_final=True,
                        )
                    )
            else:
                buf.clear()
            self._speech_active[src] = False
            self._silence_ms[src] = 0
            self._partial_elapsed_ms[src] = 0
            if src == "microphone":
                self._mic_had_speech = False
        return ready

    def close(self) -> None:
        """Immediately zero and discard all in-memory audio state."""
        for buf in self.buffers.values():
            buf.clear()
        self.echo_detector.clear()

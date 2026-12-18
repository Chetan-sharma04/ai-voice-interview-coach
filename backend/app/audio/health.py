"""Audio health monitoring per source channel."""

from __future__ import annotations

from dataclasses import dataclass

from app.schemas.events import AudioStatusPayload


@dataclass
class SourceHealthState:
    source: str
    active: bool = False
    device_name: str | None = None
    rms_db: float = -96.0
    peak_db: float = -96.0
    clipping: bool = False
    clipping_events: int = 0
    buffer_fill_pct: float = 0.0
    echo_suppressed_frames: int = 0
    duplicate_frames_dropped: int = 0
    frames_processed: int = 0
    silent_streak_frames: int = 0


class AudioHealthMonitor:
    """Monitors signal health, clipping, silence, and echo suppression."""

    def __init__(self) -> None:
        self.states: dict[str, SourceHealthState] = {
            "microphone": SourceHealthState(source="microphone"),
            "system_audio": SourceHealthState(source="system_audio"),
        }

    def set_active(self, source: str, active: bool, device_name: str | None = None) -> None:
        state = self.states[source]
        state.active = active
        if device_name is not None:
            state.device_name = device_name
        if not active:
            state.rms_db = -96.0
            state.peak_db = -96.0
            state.buffer_fill_pct = 0.0

    def update(
        self,
        source: str,
        *,
        rms_db: float,
        peak_db: float,
        clipping: bool,
        buffer_fill_pct: float,
        is_speech: bool,
        echo_suppressed: bool = False,
        duplicate_dropped: bool = False,
    ) -> AudioStatusPayload:
        state = self.states[source]
        state.active = True
        state.rms_db = rms_db
        state.peak_db = peak_db
        state.clipping = clipping
        state.buffer_fill_pct = buffer_fill_pct
        state.frames_processed += 1

        if clipping:
            state.clipping_events += 1
        if echo_suppressed:
            state.echo_suppressed_frames += 1
        if duplicate_dropped:
            state.duplicate_frames_dropped += 1
        if is_speech:
            state.silent_streak_frames = 0
        else:
            state.silent_streak_frames += 1

        health: str = "healthy"
        if not state.active:
            health = "inactive"
        elif echo_suppressed:
            health = "echo_suppressed"
        elif clipping:
            health = "clipping"
        elif state.silent_streak_frames > 40:
            health = "quiet"

        return AudioStatusPayload(
            source=source,  # type: ignore[arg-type]
            active=state.active,
            device_name=state.device_name,
            rms_db=state.rms_db,
            peak_db=state.peak_db,
            clipping=state.clipping,
            buffer_fill_pct=state.buffer_fill_pct,
            echo_suppressed_frames=state.echo_suppressed_frames,
            health=health,  # type: ignore[arg-type]
        )

    def get_status(self, source: str) -> AudioStatusPayload:
        state = self.states[source]
        health = "healthy" if state.active else "inactive"
        return AudioStatusPayload(
            source=source,  # type: ignore[arg-type]
            active=state.active,
            device_name=state.device_name,
            rms_db=state.rms_db,
            peak_db=state.peak_db,
            clipping=state.clipping,
            buffer_fill_pct=state.buffer_fill_pct,
            echo_suppressed_frames=state.echo_suppressed_frames,
            health=health,  # type: ignore[arg-type]
        )

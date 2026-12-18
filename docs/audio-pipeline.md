# macOS Audio Pipeline Architecture

## 1. Dual Independent Channels
1. **Microphone (`candidate`)**: Captured via macOS `AVAudioEngine` in `desktop/electron/native/macos-audio-helper.swift`, requiring explicit `AVCaptureDevice.authorizationStatus(for: .audio) == .authorized`.
2. **System Audio (`interviewer`)**: Captured on **macOS 14.2+** via native CoreAudio Process Tap (`CATapDescription` + `AudioHardwareCreateProcessTap` + private aggregate device + `AudioDeviceCreateIOProcIDWithBlock`), requiring explicit Screen & System Audio Recording authorization (`CGPreflightScreenCaptureAccess()`).

## 2. In-Memory Streaming & Zero Raw Audio Retention
- Native Swift helper converts audio immediately to **16 kHz, mono, signed 16-bit PCM (`pcm_s16le`)** in memory and streams base64 JSON-line frames over `stdout` to `AudioManager` (`desktop/electron/main/audio-manager.ts`).
- `AudioManager` enforces a strict bounded queue (`maxQueuedFrames = 64`), dropping backlog frames rather than growing RAM.
- Backend `SessionAudioPipeline` (`backend/app/audio/`) uses `BoundedAudioBuffer` capped at `AUDIO_MAX_BUFFER_SECONDS` (default 8 seconds / ~128,000 float32 samples per channel).
- Upon VAD endpointing or flush, `drain_pcm16()` emits transient bytes to `TranscriptionService`, which wraps them in an ephemeral `io.BytesIO` WAV buffer, calls OpenAI Speech-to-Text, and immediately truncates/zeroes the buffer.
- **No `.wav`, `.pcm`, or raw audio blobs are ever written to disk or SQLite.**

## 3. Echo & Duplicate-Audio Detection
- `EchoDuplicateDetector` (`backend/app/audio/echo_detector.py`) keeps a 1.0-second rolling in-memory reference of normalized `system_audio`.
- Incoming `microphone` frames are compared against recent `system_audio` over a 0–250 ms acoustic echo lag window using normalized cross-correlation (`AUDIO_ECHO_SIMILARITY_THRESHOLD = 0.72`).
- Identical consecutive/replayed frames are suppressed via `blake2b` frame digests.
- Health metrics (`rms_db`, `peak_db`, `clipping`, `buffer_fill_pct`, `echo_suppressed_frames`, `health`) stream continuously via `audio.status`.

## 4. Permission & Device Failure Handling
- Permission denials emit structured `audio.error` (`PERMISSION_DENIED`) with actionable instructions pointing to macOS System Settings -> Privacy & Security.
- OS versions older than macOS 14.2 emit `OS_UNSUPPORTED` for native process taps (microphone + manual transcript input remain available).

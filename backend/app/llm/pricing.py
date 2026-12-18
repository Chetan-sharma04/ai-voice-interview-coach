"""OpenAI model pricing reference for local usage and cost metadata estimation."""

from __future__ import annotations

# Approximate USD per 1M tokens (input, output) and per audio minute
MODEL_RATES: dict[str, tuple[float, float]] = {
    "gpt-4o": (2.50, 10.00),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4.1": (2.00, 8.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1-nano": (0.10, 0.40),
    "o4-mini": (1.10, 4.40),
    "text-embedding-3-small": (0.02, 0.0),
    "text-embedding-3-large": (0.13, 0.0),
}

AUDIO_RATE_PER_MINUTE_USD: dict[str, float] = {
    "gpt-4o-mini-transcribe": 0.003,
    "gpt-4o-transcribe": 0.006,
    "whisper-1": 0.006,
}

TTS_RATE_PER_1M_CHARS_USD: dict[str, float] = {
    "gpt-4o-mini-tts": 12.00,
    "tts-1": 15.00,
    "tts-1-hd": 30.00,
}


def estimate_text_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """Estimate USD cost for token-based OpenAI calls."""
    in_rate, out_rate = MODEL_RATES.get(model, (2.50, 10.00))
    cost = (input_tokens / 1_000_000.0) * in_rate + (output_tokens / 1_000_000.0) * out_rate
    return round(cost, 8)


def estimate_audio_cost_usd(model: str, audio_seconds: float) -> float:
    """Estimate USD cost for audio transcription seconds."""
    rate = AUDIO_RATE_PER_MINUTE_USD.get(model, 0.006)
    return round((max(0.0, audio_seconds) / 60.0) * rate, 8)


def estimate_tts_cost_usd(model: str, char_count: int) -> float:
    """Estimate USD cost for OpenAI text-to-speech synthesis."""
    rate = TTS_RATE_PER_1M_CHARS_USD.get(model, 15.00)
    return round((max(0, char_count) / 1_000_000.0) * rate, 8)

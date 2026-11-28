"""Joining synthesised sentences and encoding the result as mono 16-bit PCM WAV (standard library only)."""

import io
import wave

import numpy as np

PAUSE_SECONDS = 0.3  # between sentences: about a spoken full stop
FADE_SECONDS = 0.005  # a few milliseconds of fade at each sentence edge, so joins never click


def _fade(samples: np.ndarray, rate: int) -> np.ndarray:
    n = min(int(rate * FADE_SECONDS), len(samples) // 2)
    if n <= 0:
        return samples
    out = samples.copy()
    ramp = np.linspace(0.0, 1.0, n, dtype=np.float32)
    out[:n] *= ramp
    out[-n:] *= ramp[::-1]
    return out


def join_sentences(pieces: list[np.ndarray], rate: int, pause: float = PAUSE_SECONDS) -> np.ndarray:
    """Concatenate per-sentence audio with a short silence between sentences (none before or after)."""
    gap = np.zeros(int(round(rate * pause)), dtype=np.float32)
    parts = []
    for i, piece in enumerate(pieces):
        piece = np.asarray(piece, dtype=np.float32).reshape(-1)
        if not len(piece):
            continue
        if parts:
            parts.append(gap)
        parts.append(_fade(piece, rate))
    return np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)


def to_wav(samples: np.ndarray, rate: int) -> bytes:
    """float samples in [-1, 1] -> mono 16-bit little-endian PCM WAV bytes. Out-of-range values are clipped."""
    pcm = (np.clip(np.nan_to_num(samples, nan=0.0), -1.0, 1.0) * 32767.0).round().astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()

"""WAV validation and conversion to what IndicConformer expects: 16 kHz mono float32 in [-1, 1].

The browser already sends 16 kHz mono 16-bit PCM WAV (frontend/src/lib/audio/wav.ts), so the common path is a
plain decode. Other PCM WAVs are downmixed by averaging channels (as on the model card) and resampled.
Decoding uses the standard library, not torchaudio.load (which needs TorchCodec/FFmpeg in recent torchaudio).
"""

import io
import wave

import numpy as np

TARGET_RATE = 16000
MAX_SECONDS = 30.0
MIN_SECONDS = 0.1
MAX_BYTES = 2 * 1024 * 1024
RATE_RANGE = (8000, 192000)
# Silence gate: if even the loudest 30 ms of the recording is below -50 dBFS, nothing was said (the model would
# otherwise invent a syllable). Much lower than the browser's own check (whole-recording RMS 0.01, about -40 dBFS),
# so quiet speech that the app accepts is never rejected here.
SILENCE_DBFS = -50.0
FRAME_SECONDS = 0.03


class AudioError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _pcm_to_float(frames: bytes, width: int) -> np.ndarray:
    if width == 1:
        return (np.frombuffer(frames, np.uint8).astype(np.float32) - 128.0) / 128.0
    if width == 2:
        return np.frombuffer(frames, "<i2").astype(np.float32) / 32768.0
    if width == 3:
        raw = np.frombuffer(frames, np.uint8).reshape(-1, 3).astype(np.int32)
        ints = raw[:, 0] | (raw[:, 1] << 8) | (raw[:, 2] << 16)
        return (np.where(ints >= 1 << 23, ints - (1 << 24), ints)).astype(np.float32) / float(1 << 23)
    if width == 4:
        return (np.frombuffer(frames, "<i4").astype(np.float64) / float(1 << 31)).astype(np.float32)
    raise AudioError(f"unsupported WAV sample width: {width * 8} bit")


def decode_wav(data: bytes) -> tuple[np.ndarray, int]:
    """Validate and decode a PCM WAV file. Returns (mono float32 samples, sample rate)."""
    if not data:
        raise AudioError("audio is empty")
    if len(data) > MAX_BYTES:
        raise AudioError(f"audio is larger than {MAX_BYTES // (1024 * 1024)} MB", status=413)
    try:
        with wave.open(io.BytesIO(data), "rb") as w:
            channels, width, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
            frames = w.readframes(w.getnframes())
    except wave.Error as exc:
        msg = "audio must be uncompressed PCM WAV" if "unknown format" in str(exc) else "audio must be a WAV file"
        raise AudioError(msg) from None
    except (EOFError, ValueError):
        raise AudioError("audio must be a WAV file") from None
    if not RATE_RANGE[0] <= rate <= RATE_RANGE[1]:
        raise AudioError(f"unsupported sample rate: {rate} Hz")
    usable = len(frames) - len(frames) % (width * channels)  # a truncated file keeps the whole frames it has
    if usable == 0:
        raise AudioError("audio is empty")
    seconds = usable / (width * channels) / rate
    if seconds > MAX_SECONDS:
        raise AudioError(f"audio is longer than {MAX_SECONDS:g} s")
    if seconds < MIN_SECONDS:
        raise AudioError("audio is too short")
    samples = _pcm_to_float(frames[:usable], width)
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1, dtype=np.float32)
    if loudest_frame_dbfs(samples, rate) < SILENCE_DBFS:
        raise AudioError("no speech in the recording (it is silent)")
    return np.ascontiguousarray(samples, dtype=np.float32), rate


def loudest_frame_dbfs(samples: np.ndarray, rate: int) -> float:
    """Level of the loudest 30 ms frame, in dB relative to full scale (-inf for digital silence)."""
    frame = max(1, int(rate * FRAME_SECONDS))
    whole = len(samples) // frame * frame
    frames = samples[:whole].reshape(-1, frame) if whole else samples.reshape(1, -1)
    loudest = float(np.sqrt(np.mean(np.square(frames, dtype=np.float64), axis=1)).max())
    return -np.inf if loudest == 0 else 20 * np.log10(loudest)


def resample(samples: np.ndarray, rate: int) -> np.ndarray:
    import torch
    import torchaudio.functional as F

    out = F.resample(torch.from_numpy(samples), orig_freq=rate, new_freq=TARGET_RATE)
    return out.numpy().astype(np.float32, copy=False)


def prepare(data: bytes) -> tuple[np.ndarray, float]:
    """WAV bytes -> (16 kHz mono float32 samples, duration in seconds)."""
    samples, rate = decode_wav(data)
    seconds = len(samples) / rate
    if rate != TARGET_RATE:
        samples = resample(samples, rate)
    return samples, seconds

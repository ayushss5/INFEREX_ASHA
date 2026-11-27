"""Test helpers: synthetic WAV files and a fake engine standing in for the real model (nothing is downloaded)."""

import io
import wave

import numpy as np

TEXT = "रामपुर में बारह घर गई"


def make_wav(seconds: float = 1.0, rate: int = 16000, channels: int = 1, width: int = 2) -> bytes:
    n = int(round(seconds * rate))
    tone = 0.3 * np.sin(2 * np.pi * 220 * np.arange(n) / rate)
    frames = np.repeat(tone[:, None], channels, axis=1)
    if width == 1:
        pcm = (frames * 127 + 128).astype(np.uint8)
    elif width == 2:
        pcm = (frames * 32767).astype("<i2")
    elif width == 4:
        pcm = (frames * 2147483647).astype("<i4")
    else:
        raise ValueError(width)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


class FakeEngine:
    device = "cpu"

    def __init__(self, text: str = TEXT, error: Exception | None = None):
        self.text, self.error, self.calls = text, error, []

    def transcribe(self, samples, lang: str, decoder: str) -> str:
        self.calls.append((samples, lang, decoder))
        if self.error is not None:
            raise self.error
        return self.text


def named_error(name: str, base: type[Exception] = Exception, message: str = "") -> Exception:
    """An exception whose class is called `name`, to stand in for huggingface_hub / transformers errors."""
    return type(name, (base,), {})(message)

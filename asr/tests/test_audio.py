import numpy as np
import pytest

from asr.audio import MAX_BYTES, MAX_SECONDS, TARGET_RATE, AudioError, decode_wav, prepare
from asr.tests.helpers import make_wav


def test_decodes_16k_mono_pcm16_to_float32():
    samples, rate = decode_wav(make_wav(1.0))
    assert rate == 16000
    assert samples.dtype == np.float32 and samples.ndim == 1 and len(samples) == 16000
    assert 0.25 < float(np.abs(samples).max()) <= 0.31


def test_prepare_returns_model_input_and_duration():
    samples, seconds = prepare(make_wav(2.5))
    assert len(samples) == int(2.5 * TARGET_RATE) and samples.dtype == np.float32
    assert seconds == pytest.approx(2.5)


def test_stereo_is_downmixed_by_averaging_channels():
    samples, rate = decode_wav(make_wav(1.0, channels=2))
    mono, _ = decode_wav(make_wav(1.0, channels=1))
    assert samples.ndim == 1 and len(samples) == 16000
    np.testing.assert_allclose(samples, mono, atol=1e-4)


@pytest.mark.parametrize("width", [1, 4])
def test_other_pcm_widths_are_accepted(width):
    samples, _ = decode_wav(make_wav(0.5, width=width))
    assert samples.dtype == np.float32 and len(samples) == 8000
    assert float(np.abs(samples).max()) <= 1.0


def test_empty_upload_is_rejected():
    with pytest.raises(AudioError) as info:
        prepare(b"")
    assert info.value.status == 400 and "empty" in str(info.value)


def test_wav_without_frames_is_rejected():
    with pytest.raises(AudioError) as info:
        prepare(make_wav(0.0))
    assert info.value.status == 400


def test_too_short_is_rejected():
    with pytest.raises(AudioError) as info:
        prepare(make_wav(0.05))
    assert info.value.status == 400 and "short" in str(info.value)


def test_not_a_wav_is_rejected():
    with pytest.raises(AudioError) as info:
        prepare(b"OggS" + b"\x00" * 200)
    assert info.value.status == 400 and "WAV" in str(info.value)


def test_float_wav_is_rejected_with_clear_message():
    data = bytearray(make_wav(1.0))
    data[20:22] = (3).to_bytes(2, "little")  # WAVE_FORMAT_IEEE_FLOAT
    with pytest.raises(AudioError) as info:
        prepare(bytes(data))
    assert info.value.status == 400 and "PCM" in str(info.value)


def test_longer_than_30_seconds_is_rejected():
    assert MAX_SECONDS == 30
    prepare(make_wav(30.0))  # exactly the limit is fine
    with pytest.raises(AudioError) as info:
        prepare(make_wav(30.5))
    assert info.value.status == 400 and "30" in str(info.value)


def test_over_size_limit_is_413():
    assert MAX_BYTES == 2 * 1024 * 1024
    with pytest.raises(AudioError) as info:
        prepare(b"RIFF" + b"\x00" * MAX_BYTES)
    assert info.value.status == 413


def test_truncated_data_uses_the_frames_actually_present():
    data = make_wav(1.0)
    samples, _ = decode_wav(data[: 44 + 2 * 8000])  # header claims 1 s, only 0.5 s present
    assert len(samples) == 8000


def test_absurd_sample_rate_is_rejected():
    with pytest.raises(AudioError):
        prepare(make_wav(1.0, rate=4000))


def test_other_sample_rates_are_resampled_to_16k():
    pytest.importorskip("torchaudio")
    samples, seconds = prepare(make_wav(1.0, rate=48000))
    assert samples.dtype == np.float32 and samples.ndim == 1
    assert len(samples) == 16000 and seconds == pytest.approx(1.0)
    samples, _ = prepare(make_wav(2.0, rate=44100, channels=2))
    assert len(samples) == 32000


def wav_of(samples, rate: int = 16000) -> bytes:
    import io
    import wave
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


def burst(level: float, seconds: float = 1.0, rate: int = 16000):
    """Near-silence with one 150 ms syllable-like tone burst at the given peak level."""
    x = np.zeros(int(seconds * rate), np.float32)
    t = np.arange(int(0.15 * rate)) / rate
    x[rate // 4 : rate // 4 + len(t)] = level * np.sin(2 * np.pi * 220 * t)
    return x


def test_digital_silence_is_rejected():
    # integration test: one second of zeros came back as the transcript "ह"
    with pytest.raises(AudioError) as info:
        prepare(wav_of(np.zeros(16000)))
    assert info.value.status == 400 and "no speech" in str(info.value)


def test_near_silence_is_rejected():
    noise = 0.0005 * np.random.default_rng(0).standard_normal(32000)   # an open mic in a quiet room, about -66 dBFS
    with pytest.raises(AudioError) as info:
        prepare(wav_of(noise))
    assert "no speech" in str(info.value)


def test_normal_speech_level_is_accepted():
    samples, seconds = prepare(wav_of(burst(0.3)))
    assert seconds == pytest.approx(1.0)


def test_quiet_speech_is_accepted():
    # a soft syllable at -40 dBFS peak: far below normal speech, still speech
    samples, seconds = prepare(wav_of(burst(0.01)))
    assert len(samples) == 16000


def test_very_short_audio_is_still_too_short_not_silent():
    with pytest.raises(AudioError) as info:
        prepare(wav_of(np.zeros(800)))   # 0.05 s
    assert "too short" in str(info.value)

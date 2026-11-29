"""Downloading, loading and calling AI4Bharat Indic-TTS (FastPitch + HiFi-GAN, MIT licence, not gated).

Checked against the release and the library actually installed (coqui-tts 0.28.0):
- the checkpoints are the release assets <code>.zip of github.com/AI4Bharat/Indic-TTS, tag v1-checkpoints-release
  (published 2023-01-18). Each zip holds <code>/fastpitch/{best_model.pth, config.json, speakers.pth} and
  <code>/hifigan/{best_model.pth, config.json}; the speakers file is {"female": 0, "male": 1};
- AI4Bharat's inference/sample.py loads them with TTS.utils.synthesizer.Synthesizer(tts_checkpoint=...,
  tts_config_path=..., vocoder_checkpoint=..., vocoder_config=...) and calls .tts(text, speaker_name=...);
  output is float audio at 22 050 Hz;
- the .pth files are training checkpoints (FastPitch 56 M parameters, HiFi-GAN generator 14 M plus a 71 M
  discriminator, plus optimizer state). On first run they are reduced to {"model": weights} so loading reads
  ~560 MB per language instead of ~1.65 GB. They are read with torch.load(weights_only=True), never unpickled;
- the config's speakers_file is a path from AI4Bharat's training machine (models/v1/<code>/fastpitch/...), so a
  copy of the config pointing at the local speakers.pth is written next to it.

coqui-tts logs the input text (Synthesizer.tts at INFO, the tokenizer at WARNING for unknown characters), so
its loggers are silenced here: the text is health information and must never reach a log.
"""

import hashlib
import json
import logging
import os
import shutil
import time
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .languages import APP_TO_CHECKPOINT, DEFAULT_VOICE, SUPPORTED, VOICES

log = logging.getLogger("tts")

MODEL_ID = "AI4Bharat/Indic-TTS"
MODEL_RELEASE = "v1-checkpoints-release"
MODEL_NAME = f"{MODEL_ID}@{MODEL_RELEASE}"
MODEL_URL = f"https://github.com/{MODEL_ID}/releases/tag/{MODEL_RELEASE}"
ASSET_URL = f"https://github.com/{MODEL_ID}/releases/download/{MODEL_RELEASE}/{{code}}.zip"
# Size from the GitHub releases API; SHA-256 computed from the downloads on 2026-11-28 (the release publishes no
# digests, so these pin what was reviewed and catch a corrupted or replaced asset).
ASSETS = {
    "hi": (1519601621, "97837585b45ebe9454845fe98004a01f8311692016ec5b14bfbc046bda6b1203"),
    "bn": (1512955815, "4250053d69a15c75ad3e48a1e2d2ef025f75a5b22e9fde2e0a45225b6899fb6f"),
    "en": (1533476097, "df2703987372d3637a60a00705f5f43c9642fa794bc22ad13fb17b7173a3889d"),
}
MEMBERS = ("fastpitch/best_model.pth", "fastpitch/config.json", "fastpitch/speakers.pth",
           "hifigan/best_model.pth", "hifigan/config.json")
DEVICES = ("auto", "mps", "cpu")
SAMPLE_RATE = 22050
DEFAULT_SEED = 0
# One short sentence per language, synthesised once at load so the first real request does not pay for
# MPS kernel compilation (about 1.7 s on an M5).
WARMUP = {"hi": "नमस्ते.", "bn": "নমস্কার.", "en": "Hello."}


class ChecksumMismatch(RuntimeError):
    pass


class DeviceUnavailable(RuntimeError):
    pass


def default_home() -> Path:
    return Path(os.environ.get("TTS_HOME") or Path.home() / ".cache" / "bolo-asha" / "tts") / "indic-tts-v1"


def quiet_library_loggers() -> None:
    """coqui-tts and its trainer log input text; keep everything below CRITICAL out of the logs."""
    for name in ("TTS", "trainer", "numba"):
        logging.getLogger(name).setLevel(logging.CRITICAL)


# --- download and preparation --------------------------------------------------------------------------------

def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _download(url: str, part: Path, size: int, opener=urllib.request.urlopen) -> None:
    """Download url to part, resuming a partial file. No credentials are sent (public GitHub release)."""
    have = part.stat().st_size if part.exists() else 0
    if have > size:
        part.unlink()
        have = 0
    if have == size:
        return
    request = urllib.request.Request(url, headers={"Range": f"bytes={have}-"} if have else {})
    with opener(request, timeout=60) as response:
        if have and getattr(response, "status", 206) != 206:  # server ignored the range: start again
            have = 0
        with open(part, "ab" if have else "wb") as out:
            shutil.copyfileobj(response, out, length=1 << 20)


def _slim(src: Path, dst: Path) -> None:
    """Training checkpoint -> {"model": weights}. weights_only=True: tensors and plain containers only."""
    import torch

    state = torch.load(src, map_location="cpu", weights_only=True)
    torch.save({"model": state["model"]}, dst)


def prepare_checkpoint(code: str, home: Path | None = None, *, download=_download) -> Path:
    """Make sure <home>/<code> holds a verified, slimmed checkpoint. Returns that directory."""
    home = home or default_home()
    target = home / code
    if (target / "READY").exists():
        return target
    size, sha256 = ASSETS[code]
    downloads = home / "downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    part = downloads / f"{code}.zip.part"
    started = time.monotonic()
    log.info("downloading the %s checkpoint (%.1f GB) from %s", code, size / 1e9, MODEL_URL)
    download(ASSET_URL.format(code=code), part, size)
    if part.stat().st_size != size or _sha256(part) != sha256:
        part.unlink(missing_ok=True)  # never keep a bad file: the next start downloads it again
        raise ChecksumMismatch(f"the {code} checkpoint failed its size/SHA-256 check")
    work = home / f"{code}.partial"
    shutil.rmtree(work, ignore_errors=True)
    with zipfile.ZipFile(part) as archive:
        for member in MEMBERS:  # only the five known files; nothing else from the archive is written
            dest = work / member
            dest.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(f"{code}/{member}") as src, open(dest, "wb") as out:
                shutil.copyfileobj(src, out, length=1 << 20)
    for sub in ("fastpitch", "hifigan"):
        _slim(work / sub / "best_model.pth", work / sub / "model.pth")
        (work / sub / "best_model.pth").unlink()
    (work / "READY").write_text(json.dumps({"asset": ASSET_URL.format(code=code), "sha256": sha256}))
    shutil.rmtree(target, ignore_errors=True)
    work.rename(target)
    part.unlink(missing_ok=True)
    log.info("%s checkpoint ready in %.0f s", code, time.monotonic() - started)
    return target


def _local_config(directory: Path) -> Path:
    """The FastPitch config with speakers_file pointing at the local speakers.pth."""
    config = json.loads((directory / "fastpitch" / "config.json").read_text(encoding="utf-8"))
    speakers = str(directory / "fastpitch" / "speakers.pth")
    config["speakers_file"] = speakers
    config.setdefault("model_args", {})["speakers_file"] = speakers
    local = directory / "fastpitch" / "config.local.json"
    local.write_text(json.dumps(config, ensure_ascii=False, indent=1), encoding="utf-8")
    return local


# --- the engine ------------------------------------------------------------------------------------------------

@dataclass
class Voice:
    synthesizer: object
    speaker: str
    vocabulary: set[str]


class Engine:
    """One loaded FastPitch + HiFi-GAN pair per language behind a text-in, float32-samples-out call."""

    def __init__(self, voices: dict[str, Voice], device: str, sample_rate: int = SAMPLE_RATE, seed: int = DEFAULT_SEED):
        self.voices, self.device, self.sample_rate, self.seed = voices, device, sample_rate, seed
        self.languages = tuple(code for code in SUPPORTED if code in voices)

    def vocabulary(self, lang: str) -> set[str]:
        return self.voices[lang].vocabulary

    def synthesize(self, sentence: str, lang: str) -> np.ndarray:
        import torch

        voice = self.voices[lang]
        torch.manual_seed(self.seed)  # FastPitch + HiFi-GAN inference has no sampling; this is belt and braces
        with torch.inference_mode():
            wav = voice.synthesizer.tts(sentence, speaker_name=voice.speaker, split_sentences=False)
        samples = np.asarray(wav, dtype=np.float32)
        return np.trim_zeros(samples, "b")  # Synthesizer.tts appends 10 000 zero samples; the server adds its own pause


def resolve_device(requested: str) -> str:
    import torch

    if requested not in DEVICES:
        raise ValueError(f"TTS_DEVICE must be one of {', '.join(DEVICES)}")
    mps = torch.backends.mps.is_available()
    if requested == "auto":
        return "mps" if mps else "cpu"
    if requested == "mps" and not mps:
        raise DeviceUnavailable("TTS_DEVICE=mps but this machine/PyTorch build has no MPS")
    return requested


def load_voice(directory: Path, device: str, speaker: str, synthesizer_class=None) -> Voice:
    if synthesizer_class is None:
        from TTS.utils.synthesizer import Synthesizer as synthesizer_class
    synth = synthesizer_class(
        tts_checkpoint=str(directory / "fastpitch" / "model.pth"),
        tts_config_path=str(_local_config(directory)),
        vocoder_checkpoint=str(directory / "hifigan" / "model.pth"),
        vocoder_config=str(directory / "hifigan" / "config.json"),
    )
    if device != "cpu":
        synth.tts_model.to(device)
        synth.vocoder_model.to(device)
    names = set(synth.tts_model.speaker_manager.name_to_id)
    if speaker not in names:
        raise ValueError(f"speaker {speaker!r} is not in this checkpoint (it has {sorted(names)})")
    vocabulary = set(synth.tts_model.tokenizer.characters.vocab)
    return Voice(synth, speaker, vocabulary)


def load_engine(languages: tuple[str, ...] = SUPPORTED, *, device: str = "auto", voice: str = DEFAULT_VOICE,
                home: Path | None = None, seed: int = DEFAULT_SEED, threads: int | None = None,
                voices: dict[str, str] | None = None) -> Engine:
    """Download (first run), slim and load one checkpoint per language, then warm each one up. `voices` picks another
    speaker of a checkpoint for one language ({"hi": "male"}); every other language uses `voice`."""
    import torch

    quiet_library_loggers()
    voices = voices or {}
    if voice not in VOICES or any(v not in VOICES for v in voices.values()):
        raise ValueError(f"TTS_VOICE must be one of {', '.join(VOICES)}")
    if threads:
        torch.set_num_threads(threads)
    device = resolve_device(device)
    loaded = {}
    for lang in languages:
        directory = prepare_checkpoint(APP_TO_CHECKPOINT[lang], home)
        loaded[lang] = load_voice(directory, device, voices.get(lang, voice))
    engine = Engine(loaded, device, seed=seed)
    for lang in languages:
        engine.synthesize(WARMUP[lang], lang)
    return engine


# --- errors ----------------------------------------------------------------------------------------------------

def _names(exc: BaseException) -> set[str]:
    """Class names across the exception, its bases and its cause/context chain."""
    names, seen = set(), set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        names.update(cls.__name__ for cls in type(exc).__mro__)
        exc = exc.__cause__ or exc.__context__
    return names


def describe_load_error(exc: BaseException) -> str:
    """A clear, secret-free reason for /health and 503s. Never includes the exception's own message."""
    names = _names(exc)
    if "ChecksumMismatch" in names:
        return ("a downloaded checkpoint failed its SHA-256 check and was deleted; restart to download it again "
                f"(if it keeps failing, the release at {MODEL_URL} has changed)")
    if "DeviceUnavailable" in names:
        return "TTS_DEVICE=mps but MPS is not available here: set TTS_DEVICE=cpu (or auto)"
    if "ImportError" in names:
        missing = getattr(exc, "name", None)
        what = f"Python package {missing!r} is missing" if missing else "a Python package the model needs is missing"
        return f"{what}: pip install -r tts/requirements.txt"
    if "MemoryError" in names:
        return "not enough memory to load the voices (about 0.3 GB per language, plus ~1 GB while loading)"
    if isinstance(exc, OSError) and getattr(exc, "errno", None) == 28:
        return "not enough disk space: the first run needs about 1.6 GB free per language while preparing"
    if names & {"URLError", "HTTPError", "ConnectionError", "TimeoutError", "IncompleteRead", "RemoteDisconnected"}:
        return (f"could not download the checkpoints (about 1.5 GB per language, from {MODEL_URL}): "
                "check the internet connection and restart; partial downloads resume")
    if "BadZipFile" in names or "KeyError" in names:
        return "a downloaded checkpoint archive is not in the expected layout; delete TTS_HOME and restart"
    if "ValueError" in names:
        return f"invalid TTS setting or checkpoint ({type(exc).__name__}); see the sidecar's console"
    return f"model failed to load ({type(exc).__name__}); see the sidecar's console"

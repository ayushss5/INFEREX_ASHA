"""Prerecorded prompt audio, looked up by a hash of the normalised text (demo/audio/<lang>/prompts.json)."""

import hashlib
import json
from pathlib import Path

from app.lang.normalize import normalize
from app.lang.packs import load_pack


def speech_key(text: str, lang: str) -> str:
    return hashlib.sha1(normalize(text, load_pack(lang)).encode()).hexdigest()[:16]


class PrerecordedTTS:
    name = "prerecorded"
    live = False

    def __init__(self, demo_dir: str):
        self.demo_dir = Path(demo_dir)

    def clip_path(self, key: str, lang: str) -> Path | None:
        manifest = self.demo_dir / "audio" / lang / "prompts.json"
        if not manifest.exists():
            return None
        name = json.loads(manifest.read_text(encoding="utf-8")).get(key)
        path = self.demo_dir / "audio" / lang / name if name else None
        return path if path and path.is_file() else None

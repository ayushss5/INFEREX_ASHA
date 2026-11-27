from app.lang.packs import load_pack
from app.providers.base import NoClip


class ScriptedSTT:
    """Demo mode: the 'transcript' is the scripted text of the clip the user picked. Labelled as scripted in the UI."""

    name = "scripted"
    live = False

    def transcript_for(self, clip_id: str, lang: str) -> str:
        step = load_pack(lang).scenario.step(clip_id)
        if step is None:
            raise NoClip(clip_id)
        return step.transcript

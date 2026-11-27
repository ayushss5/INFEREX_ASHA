"""Print the lines to record for a language as CSV: filename,text.

Worker clips come from demo/scenarios/<lang>.json. App prompts are optional (text is always shown).
Usage: python scripts/recording_list.py hi [--prompts]
"""
import csv
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.lang.packs import load_pack  # noqa: E402

STATIC_PROMPTS = ["welcome", "press_to_speak", "readback.question", "repeat_yes_no", "ask_correction", "too_short", "saved"]


def main() -> None:
    lang = sys.argv[1]
    pack = load_pack(lang)
    out = csv.writer(sys.stdout)
    out.writerow(["filename", "text", "kind"])
    for step in pack.scenario.steps:
        out.writerow([step.audio, step.transcript, "worker"])
    if "--prompts" in sys.argv:
        for key in STATIC_PROMPTS:
            text = pack.prompts[key]
            out.writerow([f"prompt_{hashlib.sha1(text.encode()).hexdigest()[:10]}.mp3", text, "app_prompt"])


if __name__ == "__main__":
    main()

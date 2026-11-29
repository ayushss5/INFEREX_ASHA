"""What Gemma itself returns for read-back replies, before the app's safety gate (_settled_intent) and grounding check.

Wraps app.api.voice._settled_intent to record the model's raw intent and ops, then runs the replies through the real
API with real Gemma 4. Fictional data, throwaway SQLite. Run from backend/:
    PYTHONPATH=. .venv/bin/python ../benchmark/voice_repair/trace_confirm.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import app.api.voice as voice  # noqa: E402

seen = []
original = voice._settled_intent


def traced(intent, ops, text, expecting, pack):
    settled = original(intent, ops, text, expecting, pack)
    seen.append({"model_intent": intent, "model_ops": [o.model_dump() for o in ops], "settled": settled})
    return settled


voice._settled_intent = traced
sys.argv = [sys.argv[0], "gemma", "trace"]
import repro  # noqa: E402  (builds the app with real Gemma)

PHRASES = {"en": ["Yes, it is correct.", "Everything is correct.", "Yes, please save it.", "There is a mistake."],
           "hi": ["हाँ, सब सही है।", "बिल्कुल सही है।", "इसमें गलती है।"],
           "bn": ["হ্যাঁ সব ঠিক আছে", "হ্যাঁ, কিন্তু নামটা ভুল।", "এখানে ভুল আছে।"]}
rows = []
for lang, phrases in PHRASES.items():
    state, exp, _ = repro.drive(lang, repro.FULL[lang], "readback")
    for phrase in phrases:
        seen.clear()
        out = repro.turn(lang, state["visit"], exp, phrase)
        raw = seen[-1] if seen else {}
        rows.append({"lang": lang, "phrase": phrase, **raw, "final_intent": out["intent"], "next": out["next"]["kind"]})
        print(f"[{lang}] {phrase!r:32} model={raw.get('model_intent')!s:9} ops={json.dumps(raw.get('model_ops'), ensure_ascii=False)[:150]}"
              f" -> settled={raw.get('settled')} final={out['intent']} next={out['next']['kind']}")
(repro.OUT / "trace_confirm_before.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))

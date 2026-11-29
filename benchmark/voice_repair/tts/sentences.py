"""The sentences the app actually speaks, rendered from the language packs by the app's own planner, in hi, bn and en.

Equivalent content in each language: the opening instruction, the questions (name, relation, symptom, houses, age,
duration, referral), a full read-back with numbers, a duration and a facility, the confirmation question, a repeat
prompt, and health-programme terms (PHC, CHC, ASHA, ANM, ORS). Fictional names. Writes sentences.json.
Run from backend/:  PYTHONPATH=. .venv/bin/python ../benchmark/voice_repair/tts/sentences.py
"""

import json
from pathlib import Path

from app.engine.planner import readback, render
from app.lang.packs import load_pack
from app.schemas import Entry, Field, Visit

NAME = {"hi": "राहुल", "bn": "রাহুল", "en": "Rahul"}
VILLAGE = {"hi": "रामपुर", "bn": "রামপুর", "en": "Rampur"}
SYMPTOM = {"hi": "बुखार", "bn": "জ্বর", "en": "fever"}
TERMS = {"hi": "ASHA दीदी ने ANM को बताया कि ORS और CHC की जानकारी PHC पर मिलेगी।",
         "bn": "ASHA দিদি ANM-কে জানালেন যে ORS আর CHC-র তথ্য PHC-তে পাওয়া যাবে।",
         "en": "The ASHA told the ANM that ORS and CHC details are available at the PHC."}


def ok(value):
    return Field(value=value, evidence=str(value), status="confirmed", source="clarified")


def full_visit(lang: str, duration) -> Visit:
    sick = Entry(type="sick_referral", person_name=ok(NAME[lang]), relation=ok("self"), symptoms=ok(SYMPTOM[lang]),
                 duration_days=ok(duration), referred=ok("yes"), referred_to=ok("PHC"), age_years=ok(30))
    return Visit(worker_id="demo", language=lang, village=ok(VILLAGE[lang]), households_visited=ok(12), entries=[sick])


def sentences(lang: str) -> list[tuple[str, str]]:
    pack = load_pack(lang)
    who = render(pack, "who.self", person_name=NAME[lang])
    out = [
        ("opening", pack.prompts["press_to_speak"]),
        ("ask_name", render(pack, "ask.person_name")),
        ("ask_relation", render(pack, "ask.relation", person_name=NAME[lang])),
        ("ask_symptom", render(pack, "ask.symptoms", who=who)),
        ("ask_houses", render(pack, "ask.households_visited")),
        ("ask_age", render(pack, "ask.age_years", who=who)),
        ("ask_duration", render(pack, "ask.duration_days", who=who)),
        ("ask_referred", render(pack, "ask.referred", who=who)),
        ("readback_days", f"{readback(full_visit(lang, 3), pack)} {pack.prompts['readback.question']}"),
        ("readback_months", f"{readback(full_visit(lang, '1.5 months'), pack)} {pack.prompts['readback.question']}"),
        ("confirm", pack.prompts["readback.question"]),
        ("repeat", pack.prompts["repeat_yes_no"]),
        ("terms", TERMS[lang]),
    ]
    return out


if __name__ == "__main__":
    data = {lang: [{"id": i, "text": t} for i, t in sentences(lang)] for lang in ("hi", "bn", "en")}
    target = Path(__file__).parent / "sentences.json"
    target.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for lang, rows in data.items():
        for row in rows:
            print(f"[{lang}] {row['id']:15} {row['text']}")

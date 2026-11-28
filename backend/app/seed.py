"""Clearly-labelled synthetic demo records so the supervisor view has something to review.

Every name and village here is fictional; every record has is_synthetic=True.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.visits import store_visit
from app.orm import VisitRow, WorkerRow
from app.schemas import Entry, Field, Visit

WORKERS = [
    ("demo-asha-1", "Sunita (Demo)", "रामपुर", "hi"),
    ("demo-asha-2", "Rekha (Demo)", "लक्ष्मीपुर", "hi"),
    ("demo-asha-3", "Mitali (Demo)", "সোনারপুর", "bn"),
]

NAMES = {
    "hi": [("सीता देवी", "daughter", "बुखार"), ("मोहन जी", "son", "खांसी"), ("गीता", "self", "दस्त")],
    "bn": [("রিনা দাস", "daughter", "জ্বর"), ("করিম ভাই", "son", "কাশি")],
}


def _ok(value) -> Field:
    return Field(value=value, evidence=str(value), status="confirmed", source="seed")


def _visit(i: int, worker_id: str, village: str, lang: str, days_ago: int, incomplete: bool) -> Visit:
    name, relation, symptom = NAMES[lang][i % len(NAMES[lang])]
    when = datetime.now(timezone.utc) - timedelta(days=days_ago, hours=i)
    sick = Entry(type="sick_referral", person_name=_ok(name), relation=_ok(relation) if relation else Field(),
                 symptoms=_ok(symptom), referred_to=_ok("PHC"), duration_days=_ok(2 + i % 3),
                 age_years=Field(source="picker") if incomplete else _ok(4 + i % 30))
    entries = [sick]
    if i % 2 == 0:
        entries.append(Entry(type="vaccine_given", vaccine=_ok("measles"), count=_ok(1 + i % 3)))
    else:
        entries.append(Entry(type="vaccine_due", vaccine=_ok("polio"), count=_ok(1)))
    return Visit(worker_id=worker_id, language=lang, village=_ok(village), households_visited=_ok(8 + i % 9),
                 entries=entries, transcript=["(synthetic demo record)"], is_synthetic=True, confirmed_at=when)


def _add_workers(session, workers) -> bool:
    """False if another instance inserted them first (concurrent startup against a shared database)."""
    for wid, name, village, lang in workers:
        session.add(WorkerRow(id=wid, display_name=name, village=village, language=lang))
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        return False
    return True


def ensure_workers(sessions) -> None:
    """The ASHA app signs in as these demo workers, so they exist even with DEMO_SEED off (visits need a worker)."""
    with sessions() as session:
        have = set(session.scalars(select(WorkerRow.id)))
        missing = [w for w in WORKERS if w[0] not in have]
        if missing:
            _add_workers(session, missing)


def seed_if_empty(sessions) -> None:
    with sessions() as session:
        if session.scalars(select(VisitRow).limit(1)).first() or session.scalars(select(WorkerRow).limit(1)).first():
            return
        if not _add_workers(session, WORKERS):
            return
        plan = [(0, 5, 1), (1, 4, 2), (2, 3, 0)]  # (worker index, visit count, index of the incomplete visit)
        now = datetime.now(timezone.utc)
        for w, count, incomplete_at in plan:
            wid, _, village, lang = WORKERS[w]
            for i in range(count):
                v = _visit(i, wid, village, lang, days_ago=1 + i * 3 + w, incomplete=(i == incomplete_at))
                store_visit(session, v, now, revalidate=False)

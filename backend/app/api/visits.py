"""Confirmed visit records: idempotent upsert by client UUID, supervisor listing, CSV export, incentives."""

import csv
import hashlib
import io
import json
import uuid
from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.auth import require_supervisor
from app.engine.validate import is_complete, missing_or_uncertain, validate_visit
from app.incentives import IncentiveSummary, compute_incentives
from app.lang.packs import list_demo_languages, load_pack
from app.engine.answers import duration_label
from app.orm import VisitRow, WorkerRow, entry_rows, flagged_fields, needs_attention
from app.schemas import PROGRAM_FIELDS, Visit

router = APIRouter(prefix="/api")

CSV_COLUMNS = [
    "visit_id", "worker_id", "worker_name", "date", "language", "village", "households_visited", "entry_type",
    "person_name", "relation", "age_years", "vaccine", "count", "symptoms", "duration_days", "referred_to",
    "needs_attention", "flagged_fields", "is_synthetic",
    # programme visits (app/knowledge/programs.json); appended so existing columns keep their positions
    "pregnancy_month", "anc_checkups", "baby_age_days", "delivery_place", "breastfeeding", "child_age_months",
    "immunization_up_to_date",
    # who the patient is when they are someone's relative, and whether she referred them (appended in the same way)
    "patient_name", "referred",
    # how long, in her own unit ("2 months", "12 hours", "3 days"); duration_days above holds only an exact day count
    "duration",
]


def _session(request: Request):
    return request.app.state.sessions()


def _hash(visit: Visit) -> str:
    return hashlib.sha256(json.dumps(visit.record_data(), sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _already_stored(existing: VisitRow, digest: str) -> bool:
    if existing.payload_hash != digest:
        raise HTTPException(status_code=409, detail="a different visit with this id already exists")
    return False


def _unknown_worker(worker_id: str) -> HTTPException:
    return HTTPException(status_code=422, detail=f"unknown worker_id {worker_id!r}: no such worker is registered")


def store_visit(session, visit: Visit, now: datetime, revalidate: bool = True, *, require_questions: bool = False) -> bool:
    """Insert a confirmed visit and its entries in one transaction.

    Returns True if created, False if this exact visit was already stored; raises HTTPException 409 on a different
    payload under the same id and 422 for an unknown worker. Safe against a concurrent insert of the same id.
    """
    digest = _hash(visit)
    existing = session.get(VisitRow, visit.id)
    if existing:
        return _already_stored(existing, digest)
    if session.get(WorkerRow, visit.worker_id) is None:
        raise _unknown_worker(visit.worker_id)
    if revalidate and visit.language in list_demo_languages():
        visit = validate_visit(visit, load_pack(visit.language))
    if require_questions and missing_or_uncertain(visit):
        raise HTTPException(status_code=422, detail="answer the remaining visit questions before saving")
    session.add(VisitRow(
        id=visit.id, worker_id=visit.worker_id, language=visit.language, confirmed_at=visit.confirmed_at,
        is_synthetic=visit.is_synthetic, is_complete=is_complete(visit), payload=visit.model_dump(mode="json"),
        payload_hash=digest, created_at=now, entries=entry_rows(visit),
    ))
    try:
        session.commit()
    except IntegrityError:
        # Lost a race: another request stored this id (or removed the worker) after the checks above.
        session.rollback()
        existing = session.get(VisitRow, visit.id)
        if existing:
            return _already_stored(existing, digest)
        if session.get(WorkerRow, visit.worker_id) is None:
            raise _unknown_worker(visit.worker_id) from None
        raise
    return True


@router.put("/visits/{visit_id}")
def put_visit(visit_id: str, visit: Visit, request: Request) -> dict:
    if visit.id != visit_id:
        raise HTTPException(status_code=422, detail="id in path and body differ")
    if visit.confirmed_at is None:
        raise HTTPException(status_code=422, detail="only confirmed visits can be saved")
    if not request.app.state.confirmations.verified(visit):
        raise HTTPException(status_code=422, detail="this visit was not confirmed after a read-back, or it changed "
                                                    "since: read it back and confirm again")
    if visit.language not in list_demo_languages():
        raise HTTPException(status_code=422, detail="unsupported language")
    if len({e.id for e in visit.entries}) != len(visit.entries):
        raise HTTPException(status_code=422, detail="entry ids must be unique within a visit")
    with _session(request) as session:
        created = store_visit(session, visit, datetime.now(timezone.utc), require_questions=True)
        row = session.get(VisitRow, visit.id)
        return {"visit": row.payload, "created": created, "is_complete": row.is_complete}


def _utc_midnight(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=timezone.utc)


def _query(session, worker_id: str | None, date_from: date | None, date_to: date | None, complete: bool | None,
           include_synthetic: bool = True):
    q = select(VisitRow).order_by(VisitRow.confirmed_at.desc())
    if not include_synthetic:
        q = q.where(VisitRow.is_synthetic.is_(False))
    if worker_id:
        q = q.where(VisitRow.worker_id == worker_id)
    if date_from:
        q = q.where(VisitRow.confirmed_at >= _utc_midnight(date_from))
    if date_to:
        q = q.where(VisitRow.confirmed_at < _utc_midnight(date_to + timedelta(days=1)))
    if complete is not None:
        q = q.where(VisitRow.is_complete == complete)
    return session.scalars(q).all()


def _workers(session) -> dict[str, WorkerRow]:
    return {w.id: w for w in session.scalars(select(WorkerRow)).all()}


@router.get("/visits")
def list_visits(request: Request, worker_id: str | None = None, date_from: date | None = None,
                date_to: date | None = None, complete: bool | None = None, include_synthetic: bool = True) -> list[dict]:
    if worker_id is None:            # every worker's records: the supervisor's view
        require_supervisor(request)
    with _session(request) as session:
        workers = _workers(session)
        return [
            {"visit": row.payload, "is_complete": row.is_complete,
             "worker_name": workers[row.worker_id].display_name if row.worker_id in workers else row.worker_id}
            for row in _query(session, worker_id, date_from, date_to, complete, include_synthetic)
        ]


@router.get("/visits.csv")
def export_csv(request: Request, worker_id: str | None = None, date_from: date | None = None,
               date_to: date | None = None, complete: bool | None = None, include_synthetic: bool = True) -> Response:
    require_supervisor(request)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(CSV_COLUMNS)
    with _session(request) as session:
        workers = _workers(session)
        for row in _query(session, worker_id, date_from, date_to, complete, include_synthetic):
            visit = Visit(**row.payload)
            name = workers[row.worker_id].display_name if row.worker_id in workers else ""
            for entry in visit.entries or [None]:
                get = (lambda f: getattr(entry, f).value) if entry else (lambda f: None)
                days = get("duration_days")
                days = days if isinstance(days, int) and not isinstance(days, bool) else None   # "2 months" is not days
                writer.writerow([
                    visit.id, visit.worker_id, name, row.confirmed_at.date().isoformat(), visit.language,
                    visit.village.value, visit.households_visited.value, entry.type if entry else "",
                    *[get(f) for f in ("person_name", "relation", "age_years", "vaccine", "count", "symptoms")],
                    days, get("referred_to"),
                    "yes" if needs_attention(visit, entry) else "no", ";".join(flagged_fields(visit, entry)),
                    "yes" if visit.is_synthetic else "no",
                    *[get(f) for f in PROGRAM_FIELDS],
                    get("patient_name"), get("referred"),
                    duration_label(get("duration_days")),
                ])
    body = "﻿" + out.getvalue()
    return Response(body.encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"content-disposition": 'attachment; filename="bolo-asha-visits.csv"'})


DEMO_WORKER_PREFIX = "demo-"   # the seeded, clearly labelled demo workers (app/seed.py)


@router.get("/workers")
def list_workers(request: Request, include_demo: bool = True) -> list[dict]:
    require_supervisor(request)
    with _session(request) as session:
        rows = session.scalars(select(VisitRow)).all()
        return [
            {"id": w.id, "display_name": w.display_name, "village": w.village, "language": w.language,
             "is_demo": w.id.startswith(DEMO_WORKER_PREFIX),
             "total": sum(r.worker_id == w.id for r in rows),
             "incomplete": sum(r.worker_id == w.id and not r.is_complete for r in rows)}
            for w in session.scalars(select(WorkerRow).order_by(WorkerRow.id)).all()
            if include_demo or not w.id.startswith(DEMO_WORKER_PREFIX)
        ]


@router.get("/workers/{worker_id}")
def get_worker(worker_id: str, request: Request) -> dict:
    """One worker, by her id: lets the worker app check its own registration without the supervisor's list."""
    with _session(request) as session:
        w = session.get(WorkerRow, worker_id)
        if w is None:
            raise HTTPException(status_code=404, detail="no such worker")
        return {"id": w.id, "display_name": w.display_name, "village": w.village, "language": w.language,
                "is_demo": w.id.startswith(DEMO_WORKER_PREFIX)}


class NewWorker(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    display_name: str = Field(min_length=1, max_length=60)
    village: str = Field("", max_length=60)
    language: str


@router.post("/workers", status_code=201)
def create_worker(body: NewWorker, request: Request) -> dict:
    """An ASHA worker using the app for real registers once (name, village); her visits are saved under her id."""
    if body.language not in list_demo_languages():
        raise HTTPException(status_code=422, detail="unsupported language")
    worker = WorkerRow(id=f"w-{uuid.uuid4().hex[:12]}", display_name=body.display_name, village=body.village,
                       language=body.language)
    with _session(request) as session:
        session.add(worker)
        session.commit()
        return {"id": worker.id, "display_name": worker.display_name, "village": worker.village,
                "language": worker.language, "is_demo": False, "total": 0, "incomplete": 0}


@router.get("/incentives")
def incentives(request: Request, worker_id: str | None = None) -> IncentiveSummary:
    with _session(request) as session:
        return compute_incentives([Visit(**row.payload) for row in _query(session, worker_id, None, None, None)])

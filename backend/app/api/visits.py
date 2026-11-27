"""Confirmed visit records: idempotent upsert by client UUID, supervisor listing, CSV export, incentives."""

import csv
import hashlib
import io
import json
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy import select

from app.engine.validate import is_complete, validate_visit
from app.incentives import IncentiveSummary, compute_incentives
from app.lang.packs import list_demo_languages, load_pack
from app.orm import VisitRow, WorkerRow
from app.schemas import REQUIRED, Visit

router = APIRouter(prefix="/api")

CSV_COLUMNS = [
    "visit_id", "worker_id", "worker_name", "date", "language", "village", "households_visited", "entry_type",
    "person_name", "relation", "age_years", "vaccine", "count", "symptoms", "duration_days", "referred_to",
    "needs_attention", "is_synthetic",
]


def _session(request: Request):
    return request.app.state.sessions()


def _hash(visit: Visit) -> str:
    return hashlib.sha256(json.dumps(visit.model_dump(mode="json"), sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _naive_utc(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


def store_visit(session, visit: Visit, now: datetime, revalidate: bool = True) -> bool:
    """Insert a confirmed visit. Returns True if created; raises HTTPException(409) on a conflicting payload."""
    digest = _hash(visit)
    existing = session.get(VisitRow, visit.id)
    if existing:
        if existing.payload_hash != digest:
            raise HTTPException(status_code=409, detail="a different visit with this id already exists")
        return False
    if revalidate and visit.language in list_demo_languages():
        visit = validate_visit(visit, load_pack(visit.language))
    session.add(VisitRow(
        id=visit.id, worker_id=visit.worker_id, language=visit.language, confirmed_at=_naive_utc(visit.confirmed_at),
        is_synthetic=visit.is_synthetic, is_complete=is_complete(visit), payload=visit.model_dump(mode="json"),
        payload_hash=digest, created_at=_naive_utc(now),
    ))
    session.commit()
    return True


@router.put("/visits/{visit_id}")
def put_visit(visit_id: str, visit: Visit, request: Request) -> dict:
    if visit.id != visit_id:
        raise HTTPException(status_code=422, detail="id in path and body differ")
    if visit.confirmed_at is None:
        raise HTTPException(status_code=422, detail="only confirmed visits can be saved")
    if visit.language not in list_demo_languages():
        raise HTTPException(status_code=422, detail="unsupported language")
    with _session(request) as session:
        created = store_visit(session, visit, datetime.now(timezone.utc))
        row = session.get(VisitRow, visit.id)
        return {"visit": row.payload, "created": created, "is_complete": row.is_complete}


def _query(session, worker_id: str | None, date_from: date | None, date_to: date | None, complete: bool | None):
    q = select(VisitRow).order_by(VisitRow.confirmed_at.desc())
    if worker_id:
        q = q.where(VisitRow.worker_id == worker_id)
    if date_from:
        q = q.where(VisitRow.confirmed_at >= datetime.combine(date_from, datetime.min.time()))
    if date_to:
        q = q.where(VisitRow.confirmed_at < datetime.combine(date_to + timedelta(days=1), datetime.min.time()))
    if complete is not None:
        q = q.where(VisitRow.is_complete == complete)
    return session.scalars(q).all()


def _workers(session) -> dict[str, WorkerRow]:
    return {w.id: w for w in session.scalars(select(WorkerRow)).all()}


@router.get("/visits")
def list_visits(request: Request, worker_id: str | None = None, date_from: date | None = None,
                date_to: date | None = None, complete: bool | None = None) -> list[dict]:
    with _session(request) as session:
        workers = _workers(session)
        return [
            {"visit": row.payload, "is_complete": row.is_complete,
             "worker_name": workers[row.worker_id].display_name if row.worker_id in workers else row.worker_id}
            for row in _query(session, worker_id, date_from, date_to, complete)
        ]


def _attention(visit: Visit, entry) -> bool:
    fields = [visit.village, visit.households_visited] + ([getattr(entry, f) for f in REQUIRED[entry.type]] if entry else [])
    return any(f.status != "confirmed" for f in fields)


@router.get("/visits.csv")
def export_csv(request: Request, worker_id: str | None = None, date_from: date | None = None,
               date_to: date | None = None, complete: bool | None = None) -> Response:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(CSV_COLUMNS)
    with _session(request) as session:
        workers = _workers(session)
        for row in _query(session, worker_id, date_from, date_to, complete):
            visit = Visit(**row.payload)
            name = workers[row.worker_id].display_name if row.worker_id in workers else ""
            for entry in visit.entries or [None]:
                get = (lambda f: getattr(entry, f).value) if entry else (lambda f: None)
                writer.writerow([
                    visit.id, visit.worker_id, name, row.confirmed_at.date().isoformat(), visit.language,
                    visit.village.value, visit.households_visited.value, entry.type if entry else "",
                    *[get(f) for f in ("person_name", "relation", "age_years", "vaccine", "count", "symptoms", "duration_days", "referred_to")],
                    "yes" if _attention(visit, entry) else "no", "yes" if visit.is_synthetic else "no",
                ])
    body = "﻿" + out.getvalue()
    return Response(body.encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"content-disposition": 'attachment; filename="bolo-asha-visits.csv"'})


@router.get("/workers")
def list_workers(request: Request) -> list[dict]:
    with _session(request) as session:
        rows = session.scalars(select(VisitRow)).all()
        return [
            {"id": w.id, "display_name": w.display_name, "village": w.village, "language": w.language,
             "total": sum(r.worker_id == w.id for r in rows),
             "incomplete": sum(r.worker_id == w.id and not r.is_complete for r in rows)}
            for w in session.scalars(select(WorkerRow).order_by(WorkerRow.id)).all()
        ]


@router.get("/incentives")
def incentives(request: Request, worker_id: str | None = None) -> IncentiveSummary:
    with _session(request) as session:
        return compute_incentives([Visit(**row.payload) for row in _query(session, worker_id, None, None, None)])

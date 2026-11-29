"""Tables. supabase/migrations/20261127000000_init.sql must create exactly this schema (tests/test_postgres.py checks).

Timestamps are timezone-aware UTC on both backends; payload is JSONB on PostgreSQL and JSON text on SQLite.
"""

from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Integer, Text, func, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from app.engine.validate import required_fields
from app.schemas import ENTRY_FIELDS, Entry, Field, Visit

INT32 = range(-(2**31), 2**31)


class UTCDateTime(TypeDecorator):
    """timestamptz on PostgreSQL. Values always come back as aware UTC; naive input is taken to be UTC."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        value = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
        return value.replace(tzinfo=None) if dialect.name == "sqlite" else value

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


Payload = JSON().with_variant(JSONB(), "postgresql")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class WorkerRow(Base):
    __tablename__ = "workers"
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    display_name: Mapped[str] = mapped_column(Text)
    village: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, server_default=func.now())


class VisitRow(Base):
    __tablename__ = "visits"
    id: Mapped[str] = mapped_column(Text, primary_key=True)  # client-generated UUID: the idempotency key
    worker_id: Mapped[str] = mapped_column(Text, ForeignKey("workers.id"))
    language: Mapped[str] = mapped_column(Text)
    confirmed_at: Mapped[datetime] = mapped_column(UTCDateTime)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    is_complete: Mapped[bool] = mapped_column(Boolean)
    payload: Mapped[dict] = mapped_column(Payload)  # the full Visit, incl. transcript and correction history
    payload_hash: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, server_default=func.now())
    entries: Mapped[list["VisitEntryRow"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, order_by="VisitEntryRow.position")


Index("ix_visits_worker_id_confirmed_at", VisitRow.worker_id, VisitRow.confirmed_at.desc())
Index("ix_visits_confirmed_at", VisitRow.confirmed_at)
Index("ix_visits_is_complete", VisitRow.is_complete)


class VisitEntryRow(Base):
    """One extracted entry of a visit in queryable form, written in the same transaction as the visit."""

    __tablename__ = "visit_entries"
    visit_id: Mapped[str] = mapped_column(Text, ForeignKey("visits.id", ondelete="CASCADE"), primary_key=True)
    entry_id: Mapped[str] = mapped_column(Text, primary_key=True)
    position: Mapped[int] = mapped_column(Integer)
    type: Mapped[str] = mapped_column(Text)
    person_name: Mapped[str | None] = mapped_column(Text)
    relation: Mapped[str | None] = mapped_column(Text)
    age_years: Mapped[int | None] = mapped_column(Integer)
    vaccine: Mapped[str | None] = mapped_column(Text)
    count: Mapped[int | None] = mapped_column(Integer)
    symptoms: Mapped[str | None] = mapped_column(Text)
    duration_days: Mapped[int | None] = mapped_column(Integer)
    referred_to: Mapped[str | None] = mapped_column(Text)
    needs_attention: Mapped[bool] = mapped_column(Boolean)


def _unresolved(field: Field) -> bool:
    """Something was recorded or said for this field, and it is still not confirmed."""
    return field.status != "confirmed" and (field.value is not None or bool(field.evidence))


def flagged_fields(visit: Visit, entry: Entry | None) -> list[str]:
    """What the supervisor should look at: any required field not confirmed, and any other field left unresolved
    (a value still to be checked, an unsupported relation, something she said she does not know)."""
    out = [name for name in ("village", "households_visited") if getattr(visit, name).status != "confirmed"]
    if entry is not None:
        required = required_fields(entry)
        out += [f for f in ENTRY_FIELDS if getattr(entry, f).status != "confirmed"
                and (f in required or _unresolved(getattr(entry, f)))]
    return out


def needs_attention(visit: Visit, entry: Entry | None) -> bool:
    return bool(flagged_fields(visit, entry))


def _text(value) -> str | None:
    return None if value is None else str(value)


def _int(value) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number in INT32 else None


def entry_rows(visit: Visit) -> list[VisitEntryRow]:
    return [
        VisitEntryRow(
            entry_id=e.id, position=i, type=e.type, person_name=_text(e.person_name.value),
            relation=_text(e.relation.value), age_years=_int(e.age_years.value), vaccine=_text(e.vaccine.value),
            count=_int(e.count.value), symptoms=_text(e.symptoms.value), duration_days=_int(e.duration_days.value),
            referred_to=_text(e.referred_to.value), needs_attention=needs_attention(visit, e),
        )
        for i, e in enumerate(visit.entries)
    ]

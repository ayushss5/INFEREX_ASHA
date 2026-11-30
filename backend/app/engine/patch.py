"""Field-level patches: the only way a visit changes after extraction. Every change is recorded in history."""

from datetime import datetime

from app.schemas import ENTRY_FIELDS, NUMERIC_FIELDS, Entry, Field, FieldSource, HistoryItem, PatchOp, Visit

VISIT_FIELDS = {"village", "households_visited", "illness_reported"}


class PatchError(ValueError):
    pass


def _entry(visit: Visit, entry_id: str) -> Entry:
    for entry in visit.entries:
        if entry.id == entry_id:
            return entry
    raise PatchError(f"unknown entry {entry_id}")


def _resolve(visit: Visit, path: str) -> tuple[object, str]:
    parts = path.split("/")
    if len(parts) == 1 and parts[0] in VISIT_FIELDS:
        return visit, parts[0]
    if len(parts) == 3 and parts[0] == "entries" and parts[2] in ENTRY_FIELDS:
        return _entry(visit, parts[1]), parts[2]
    raise PatchError(f"unknown path {path}")


def _new_field(name: str, op: PatchOp, source: FieldSource) -> Field:
    value = op.value
    if isinstance(value, str) and name in NUMERIC_FIELDS and value.strip().isdigit():
        value = int(value)
    return Field(value=value, evidence=op.evidence, source=source)


def apply_patch(visit: Visit, ops: list[PatchOp], source: FieldSource, now: datetime) -> Visit:
    if visit.confirmed_at is not None:
        raise PatchError("confirmed visits are read-only")
    v = visit.model_copy(deep=True)
    for op in ops:
        if op.op == "set":
            target, name = _resolve(v, op.path)
            previous = getattr(target, name)
            old = previous.value if previous is not None else None
            new = _new_field(name, op, source)
            setattr(target, name, new)
            v.history.append(HistoryItem(at=now, path=op.path, old=old, new=new.value, source=source))
        elif op.op == "add_entry":
            data = dict(op.value or {})
            fields = {k: Field(value=val, evidence=op.evidence, source=source) for k, val in data.items() if k in ENTRY_FIELDS}
            entry = Entry(type=data.get("type", "home_visit"), **fields)
            v.entries.append(entry)
            v.history.append(HistoryItem(at=now, path=f"entries/{entry.id}", old=None, new=entry.type, source=source))
        elif op.op == "remove_entry":
            entry = _entry(v, op.path.split("/")[-1])
            v.entries.remove(entry)
            v.history.append(HistoryItem(at=now, path=op.path, old=entry.type, new=None, source=source))
    return v

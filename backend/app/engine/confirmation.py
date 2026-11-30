"""Server-issued proof that a visit was read back and then confirmed with a plain yes.

The voice API is stateless (the client holds the visit between turns), so the server signs what it decided:
- a read-back token, with every read-back, for exactly the recorded fields that were read back;
- a confirmation token, with ready_to_save, for the whole visit including the confirmation time.
A save needs a valid confirmation token. So a client cannot fabricate a confirmation, a correction (which changes the
fields) needs a new read-back and a new yes, and nothing can change after the yes. HMAC-SHA256 with a server key.
"""

import hashlib
import hmac
import json
import logging
import os
import secrets
from datetime import datetime
from pathlib import Path

from sqlalchemy.engine import URL

from app.schemas import Visit

log = logging.getLogger("bolo.confirmation")
RECORD = ("id", "worker_id", "language", "village", "households_visited", "entries", "is_synthetic")
KEY_FILE = "bolo-confirmation.key"


def _canonical(data) -> bytes:
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


class Confirmations:
    def __init__(self, key: bytes):
        self._key = key

    def _sign(self, purpose: str, data) -> str:
        return hmac.new(self._key, purpose.encode() + b"\n" + _canonical(data), hashlib.sha256).hexdigest()

    @staticmethod
    def _record(visit: Visit) -> dict:
        data = visit.record_data()
        return {k: data[k] for k in (*RECORD, "illness_reported") if k in data}

    @staticmethod
    def _whole(visit: Visit) -> dict:
        data = visit.record_data()
        data.pop("confirmation_token", None)
        return data

    def readback_token(self, visit: Visit) -> str:
        return self._sign("readback", self._record(visit))

    def readback_ok(self, visit: Visit, token) -> bool:
        """This server read back exactly these recorded fields (later words in the transcript do not matter)."""
        return isinstance(token, str) and hmac.compare_digest(token, self.readback_token(visit))

    def confirm(self, visit: Visit, now: datetime) -> Visit:
        v = visit.model_copy(deep=True)
        v.confirmed_at, v.confirmation_token = now, None
        v.confirmation_token = self._sign("confirmed", self._whole(v))
        return v

    def verified(self, visit: Visit) -> bool:
        """This server confirmed exactly this visit: same fields, transcript, history and confirmation time."""
        token = visit.confirmation_token
        return (visit.confirmed_at is not None and isinstance(token, str)
                and hmac.compare_digest(token, self._sign("confirmed", self._whole(visit))))


def load_key(secret: str | None, database: URL, data_dir: str | None = None, *,
             require_persistent: bool = False) -> tuple[bytes, str]:
    """The signing key, and where it comes from (never the key itself):
    1. CONFIRMATION_SECRET when set: the same in every process and on every host (Render, PostgreSQL, scaling out);
    2. else a key file beside the SQLite database file, or in the data directory (/data in the container), created
       once (0600) and then read by every process using that disk, so confirmations outlive restarts and redeploys;
    3. else a key for this process only: a visit confirmed now cannot be saved after a restart (warned)."""
    if secret:
        return secret.encode(), "CONFIRMATION_SECRET"
    from app import db   # late: db imports the ORM, which this module must not depend on at import time

    for folder in _key_folders(database, data_dir):
        if require_persistent and not db.on_persistent_mount(folder):
            continue                     # production: a key in a temporary folder would void confirmations on restart
        path = folder / KEY_FILE
        try:
            if key := _read_or_create(path):
                return key, str(path)
        except OSError as exc:
            log.warning("cannot keep the confirmation key in %s (%s)", folder, type(exc).__name__)
    if require_persistent:
        raise RuntimeError("CONFIRMATION_SECRET is not set and no persistent folder holds a signing key: set "
                           "CONFIRMATION_SECRET (Render can generate it) or mount a persistent disk at DATA_DIR")
    log.warning("CONFIRMATION_SECRET is not set and no persistent folder is available: a visit confirmed now can be "
                "saved only until this process restarts, and only by this process")
    return secrets.token_bytes(32), "this process only"


def _key_folders(database: URL, data_dir: str | None):
    if database.get_backend_name() == "sqlite" and database.database not in (None, "", ":memory:"):
        yield Path(database.database).resolve().parent
    if data_dir and Path(data_dir).is_dir():
        yield Path(data_dir)


def _read_or_create(path: Path) -> bytes:
    """Create the key file once (exclusively, owner-only); every later or concurrent caller reads the same key."""
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    return path.read_text().strip().encode()

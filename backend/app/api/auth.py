"""Supervisor access: one shared password (SUPERVISOR_PASSWORD) over HTTP Basic, checked in constant time.

Protects the records of every worker: the all-visits list, the CSV export, the worker list and the supervisor page.
A worker's own calls (her visits and incentives by her id, registering, the visit conversation) stay open, as the
worker app has no login. Without a password (development) nothing is protected; production refuses to start without one.
"""

import base64
import binascii
import secrets

from fastapi import HTTPException, Request

REALM = 'Basic realm="Bolo ASHA supervisor", charset="UTF-8"'


def require_supervisor(request: Request) -> None:
    password = request.app.state.settings.supervisor_password
    if not password:
        return
    header = request.headers.get("authorization", "")
    scheme, _, encoded = header.partition(" ")
    given = ""
    if scheme.lower() == "basic":
        try:
            given = base64.b64decode(encoded, validate=True).decode("utf-8").partition(":")[2]
        except (binascii.Error, UnicodeDecodeError):
            given = ""
    if not secrets.compare_digest(given.encode(), password.encode()):
        raise HTTPException(status_code=401, detail="supervisor sign-in required", headers={"WWW-Authenticate": REALM})

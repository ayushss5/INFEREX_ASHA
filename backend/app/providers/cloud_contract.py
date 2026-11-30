"""Bounded wire contract shared by the application and the inference gateway."""

import json
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Annotated, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, create_model, field_validator, model_validator

from app.providers.extract_ollama import DraftEntry, DraftField, DraftOp, ExtractionDraft, TurnDraft
from app.schemas import ENTRY_FIELDS, EntryType

MODEL = "gemma-4-26b-a4b-it"
GATEWAY_STATUS_HEADER = "X-Bolo-Gateway-Status"
MAX_BODY = 16_384
MAX_RESPONSE = 65_536
MAX_ENTRIES = 12


def field_paths(entries: list[EntryType]) -> list[str]:
    return ["village", "households_visited", *(
        f"entries/{index}/{field}" for index in range(len(entries)) for field in ENTRY_FIELDS
    )]


class TurnContext(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    entries: list[EntryType] = Field(max_length=MAX_ENTRIES)
    kind: Literal["answer", "confirm", "correction", "other"]
    path: str | None = Field(default=None, max_length=50)

    @model_validator(mode="after")
    def check_path(self):
        if self.kind == "answer":
            if self.path not in field_paths(self.entries):
                raise ValueError("invalid answer path")
        elif self.path is not None:
            raise ValueError("unexpected answer path")
        return self


class InferenceInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    fictional: StrictBool
    language: Literal["bn", "hi", "en"]
    transcript: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2_400)]
    turn: TurnContext | None = None

    @field_validator("fictional")
    @classmethod
    def require_fictional(cls, value: bool) -> bool:
        if not value:
            raise ValueError("fictional data acknowledgement is required")
        return value


class CloudField(DraftField):
    model_config = ConfigDict(extra="forbid", strict=True)
    value: Annotated[str, StringConstraints(max_length=300)] | int | None = None
    evidence: str = Field(default="", max_length=300)
    confidence: float = Field(default=0, ge=0, le=1)


class _CloudEntryBase(DraftEntry):
    model_config = ConfigDict(extra="forbid", strict=True)


CloudEntry = create_model("CloudEntry", __base__=_CloudEntryBase,
                          **{name: (CloudField, Field(default_factory=CloudField)) for name in ENTRY_FIELDS})


class CloudExtraction(ExtractionDraft):
    model_config = ConfigDict(extra="forbid", strict=True)
    village: CloudField
    households_visited: CloudField
    entries: list[CloudEntry] = Field(max_length=MAX_ENTRIES)


class CloudOp(DraftOp):
    model_config = ConfigDict(extra="forbid", strict=True)
    op: Literal["set"]
    path: str = Field(max_length=50)
    value: Annotated[str, StringConstraints(max_length=300)] | int | None = None
    evidence: str = Field(default="", max_length=300)


class CloudTurn(TurnDraft):
    model_config = ConfigDict(extra="forbid", strict=True)
    ops: list[CloudOp] = Field(max_length=8)


def retry_after(value: str | None, default: int) -> int:
    """Handle provider seconds or HTTP dates without trusting unbounded delays."""
    try:
        delay = int(value)
    except (TypeError, ValueError):
        try:
            delay = (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds()
        except (TypeError, ValueError, OverflowError):
            delay = default
    return min(86_400, max(1, int(delay + 0.999)))


async def bounded_json(response: httpx.Response):
    data = bytearray()
    async for chunk in response.aiter_bytes():
        if len(data) + len(chunk) > MAX_RESPONSE:
            raise ValueError("oversized inference response")
        data.extend(chunk)
    return json.loads(data)

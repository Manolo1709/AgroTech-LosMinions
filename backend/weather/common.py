"""Tipos y normalización compartidos por adaptadores meteorológicos."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class FetchResult:
    source: str
    endpoint: str
    params: dict[str, Any]
    requested_at: datetime
    status_code: int
    content_type: str
    body: str
    scope: str

    def json(self) -> Any:
        return json.loads(self.body)

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.body.encode("utf-8")).hexdigest()


class SourceError(RuntimeError):
    """Error HTTP conservando la respuesta, si el servidor llegó a responder."""

    def __init__(self, result: FetchResult):
        super().__init__(f"{result.source} respondió HTTP {result.status_code}")
        self.result = result


def stable_hash(*parts: object) -> str:
    """Clave reproducible para deduplicar observaciones normalizadas."""
    payload = json.dumps(parts, ensure_ascii=False, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def finite_number(value: object) -> float | None:
    """Convierte un valor numérico de API y rechaza nulos, infinitos y NaN."""
    if value is None or value == "":
        return None
    try:
        number = float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def parse_datetime(value: object) -> datetime | None:
    """Lee ISO-8601 y devuelve una fecha con zona horaria cuando es posible."""
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None

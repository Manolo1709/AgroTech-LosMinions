"""Cliente de solo lectura para el dashboard remoto de Tilth."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import httpx

from backend.weather.common import FetchResult, SourceError


def fetch_dashboard(
    client: httpx.Client,
    endpoint: str,
    api_key: str,
    requested_at: datetime,
) -> FetchResult:
    """Obtiene el dashboard protegido y conserva la respuesta JSON original."""
    if not endpoint or not api_key:
        result = FetchResult(
            source="tilth_dashboard",
            endpoint=endpoint or "https://tilth.es/api/dashboard",
            params={},
            requested_at=requested_at,
            status_code=0,
            content_type="",
            body="Falta configurar TILTH_API_URL o TILTH_API_KEY",
            scope="dashboard",
        )
        raise SourceError(result)

    try:
        response = client.get(
            endpoint,
            headers={"Accept": "application/json", "X-API-Key": api_key},
        )
    except httpx.HTTPError as error:
        result = FetchResult(
            source="tilth_dashboard",
            endpoint=endpoint,
            params={},
            requested_at=requested_at,
            status_code=0,
            content_type="",
            body=str(error),
            scope="dashboard",
        )
        raise SourceError(result) from error

    result = FetchResult(
        source="tilth_dashboard",
        endpoint=str(response.request.url),
        params={},
        requested_at=requested_at,
        status_code=response.status_code,
        content_type=response.headers.get("content-type", ""),
        body=response.text,
        scope="dashboard",
    )
    if not response.is_success:
        raise SourceError(result)
    return result


def dashboard_parcels(payload: Any) -> list[dict[str, Any]]:
    """Valida la estructura mínima que expone `/api/dashboard`."""
    if not isinstance(payload, dict):
        raise ValueError("El dashboard de Tilth debe ser un objeto JSON")
    parcels = payload.get("parcels")
    if not isinstance(parcels, list):
        raise ValueError("El dashboard de Tilth no contiene una lista 'parcels'")
    return [parcel for parcel in parcels if isinstance(parcel, dict)]

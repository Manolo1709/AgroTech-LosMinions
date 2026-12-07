"""Adaptador Open-Meteo para archivo histórico y previsión horaria."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx

from backend.weather.common import FetchResult, SourceError, finite_number, parse_datetime

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
VARIABLES = (
    "temperature_2m",
    "relative_humidity_2m",
    "precipitation",
    "shortwave_radiation",
    "et0_fao_evapotranspiration",
)
VARIABLES_NORMALIZED = {
    "temperature_2m": ("air_temperature", "°C", "instant", "modelled"),
    "relative_humidity_2m": ("relative_humidity", "%", "instant", "modelled"),
    "precipitation": ("precipitation", "mm", "preceding_hour_sum", "modelled"),
    "shortwave_radiation": ("solar_radiation", "W/m²", "preceding_hour_mean", "modelled"),
    "et0_fao_evapotranspiration": ("et0", "mm", "preceding_hour_sum", "provider_calculated"),
}


def _request(
    client: httpx.Client,
    endpoint: str,
    params: dict[str, Any],
    scope: str,
    requested_at: datetime,
) -> FetchResult:
    try:
        response = client.get(endpoint, params=params)
    except httpx.HTTPError as error:
        result = FetchResult(
            "open_meteo", endpoint, params, requested_at, 0, "", str(error), scope
        )
        raise SourceError(result) from error
    result = FetchResult(
        "open_meteo", str(response.request.url), params, requested_at,
        response.status_code, response.headers.get("content-type", ""),
        response.text, scope,
    )
    if not response.is_success:
        raise SourceError(result)
    return result


def fetch_archive(
    client: httpx.Client,
    latitude: float,
    longitude: float,
    start: date,
    end: date,
    requested_at: datetime,
) -> FetchResult:
    """Descarga el análisis histórico con su resolución horaria nativa."""
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "hourly": ",".join(VARIABLES),
        "timezone": "UTC",
        "temperature_unit": "celsius",
        "precipitation_unit": "mm",
    }
    scope = f"{latitude:.4f},{longitude:.4f}"
    return _request(client, ARCHIVE_URL, params, scope, requested_at)


def fetch_forecast(
    client: httpx.Client,
    latitude: float,
    longitude: float,
    forecast_days: int,
    requested_at: datetime,
) -> FetchResult:
    """Descarga previsión horaria y registra cuándo se obtuvo esta versión."""
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "hourly": ",".join(VARIABLES),
        "forecast_days": forecast_days,
        "timezone": "UTC",
        "temperature_unit": "celsius",
        "precipitation_unit": "mm",
    }
    scope = f"{latitude:.4f},{longitude:.4f}"
    return _request(client, FORECAST_URL, params, scope, requested_at)


def normalize(
    result: FetchResult,
    parcel_id: int,
    point_id: str,
    data_kind: str,
) -> list[dict[str, Any]]:
    """Convierte matrices horarias paralelas en observaciones escalares UTC."""
    payload = result.json()
    hourly = payload.get("hourly")
    if not isinstance(hourly, dict) or not isinstance(hourly.get("time"), list):
        raise ValueError("Open-Meteo no devolvió el bloque hourly esperado")
    units = payload.get("hourly_units") or {}
    times = hourly["time"]
    rows: list[dict[str, Any]] = []

    for source_variable, (variable, unit, interval_kind, measurement_kind) in VARIABLES_NORMALIZED.items():
        values = hourly.get(source_variable)
        if not isinstance(values, list):
            continue
        source_unit = str(units.get(source_variable) or unit)
        if len(values) != len(times):
            raise ValueError(f"Longitudes distintas para {source_variable} en Open-Meteo")
        for timestamp_text, raw_value in zip(times, values):
            timestamp = parse_datetime(timestamp_text)
            value = finite_number(raw_value)
            if timestamp is None or value is None:
                continue
            valid_to = timestamp.astimezone(timezone.utc)
            valid_from = valid_to - timedelta(hours=1) if interval_kind.startswith("preceding_hour") else valid_to
            rows.append({
                "source": "open_meteo",
                "point_id": point_id,
                "parcel_id": parcel_id,
                "variable": variable,
                "source_variable": source_variable,
                "value": value,
                "unit": unit,
                "source_unit": source_unit,
                "valid_from": valid_from,
                "valid_to": valid_to if valid_from != valid_to else None,
                "local_date": None,
                "resolution_seconds": 3600,
                "data_kind": data_kind,
                "measurement_kind": measurement_kind,
                # La API Forecast no expone en esta respuesta la inicialización del modelo.
                # Se usa el instante de captura como vintage reproducible de la respuesta.
                "issued_at": result.requested_at if data_kind == "forecast" else None,
            })
    return rows

"""Adaptador de la API REST diaria de la Red RIA de IFAPA."""

from __future__ import annotations

import math
import re
import unicodedata
from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from backend.weather.common import FetchResult, SourceError, finite_number

BASE_URL = "https://www.juntadeandalucia.es/agriculturaypesca/ifapa/riaws"
LOCAL_ZONE = ZoneInfo("Europe/Madrid")

# Variables que publica RIA en su ficha y API diaria. El valor de radiación es
# energía diaria; se conserva como MJ/m² por día, no se transforma en potencia.
FIELDS: dict[str, tuple[str, str, str, tuple[str, ...]]] = {
    "tempmax": ("air_temperature_max", "°C", "provider_measured", ("tempmax", "temperaturamaxima", "temperaturamax")),
    "tempmedia": ("air_temperature_mean", "°C", "provider_measured", ("tempmedia", "temperaturamedia", "temperaturamed")),
    "tempmin": ("air_temperature_min", "°C", "provider_measured", ("tempmin", "temperaturaminima", "temperaturamin")),
    "humedadmax": ("relative_humidity_max", "%", "provider_measured", ("humedadmax", "humedadrelativamaxima")),
    "humedadmedia": ("relative_humidity_mean", "%", "provider_measured", ("humedadmedia", "humedadrelativamedia")),
    "humedadmin": ("relative_humidity_min", "%", "provider_measured", ("humedadmin", "humedadrelativaminima")),
    "et0": ("et0", "mm", "provider_calculated", ("et0", "evapotranspiracionreferencia")),
    "precipitacion": ("precipitation", "mm", "provider_measured", ("precipitacion", "precipitaciondiaria")),
    "radiacion": ("solar_radiation", "MJ/m²", "provider_measured", ("radiacion", "radiacionsolar")),
    "velviento": ("wind_speed_mean", "m/s", "provider_measured", ("velviento", "velocidadviento", "velocidadvientomedia")),
    "velvientomax": ("wind_speed_max", "m/s", "provider_measured", ("velvientomax", "velocidadvientomaxima")),
    "dirviento": ("wind_direction", "°", "provider_measured", ("dirviento", "direccionviento")),
}


def _request(
    client: httpx.Client,
    path: str,
    params: dict[str, Any],
    scope: str,
    requested_at: datetime,
) -> FetchResult:
    endpoint = f"{BASE_URL}{path}"
    try:
        response = client.get(endpoint, params=params)
    except httpx.HTTPError as error:
        result = FetchResult("ifapa_ria", endpoint, params, requested_at, 0, "", str(error), scope)
        raise SourceError(result) from error
    result = FetchResult(
        "ifapa_ria", str(response.request.url), params, requested_at,
        response.status_code, response.headers.get("content-type", ""),
        response.text, scope,
    )
    if not response.is_success:
        raise SourceError(result)
    return result


def fetch_stations(client: httpx.Client, requested_at: datetime) -> FetchResult:
    """Lee el catálogo público de estaciones; no requiere clave."""
    return _request(client, "/estaciones", {}, "catalog", requested_at)


def _key(value: object) -> str:
    normalized = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", normalized)


def _dig(record: dict[str, Any], names: tuple[str, ...]) -> Any:
    normalized = {_key(key): value for key, value in record.items()}
    for name in names:
        if _key(name) in normalized:
            return normalized[_key(name)]
    return None


def _source_field(record: dict[str, Any], aliases: tuple[str, ...]) -> str | None:
    alias_keys = {_key(alias) for alias in aliases}
    return next((str(name) for name in record if _key(name) in alias_keys), None)


def _coordinate(value: object, latitude: bool) -> float | None:
    """Acepta grados decimales y coordenadas DMS compactas publicadas por RIA."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        return number if abs(number) <= (90 if latitude else 180) else None
    text = str(value).strip().upper().replace(",", ".")
    try:
        number = float(text)
        return number if abs(number) <= (90 if latitude else 180) else None
    except ValueError:
        pass
    # El catálogo andaluz publica DMS compactos con milésimas de segundo,
    # p. ej. 364308000N = 36°43'08.000" N.
    compact = re.fullmatch(r"(\d{2})(\d{2})(\d{2})(\d{3})([NSEW])", text.replace(" ", ""))
    if compact:
        degrees, minutes, seconds, millis, hemisphere = compact.groups()
        result = int(degrees) + int(minutes) / 60 + (int(seconds) + int(millis) / 1000) / 3600
        if hemisphere in ("S", "W"):
            result *= -1
        return result if abs(result) <= (90 if latitude else 180) else None
    match = re.fullmatch(r"(\d{2})(\d{2})(\d{2}(?:\.\d+)?)([NSEW])", text.replace(" ", ""))
    if not match:
        return None
    degrees, minutes, seconds, hemisphere = match.groups()
    result = int(degrees) + int(minutes) / 60 + float(seconds) / 3600
    if hemisphere in ("S", "W"):
        result *= -1
    if abs(result) > (90 if latitude else 180):
        return None
    return result


def _objects(payload: Any) -> list[dict[str, Any]]:
    """Desenvuelve listas y envoltorios habituales de respuestas REST."""
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for value in payload.values():
            if isinstance(value, list) and value and isinstance(value[0], dict):
                return value
            if isinstance(value, dict):
                nested = _objects(value)
                if nested:
                    return nested
    return []


def parse_stations(payload: Any) -> list[dict[str, Any]]:
    """Extrae estaciones activas con identificadores de provincia y estación."""
    stations: list[dict[str, Any]] = []
    for item in _objects(payload):
        province = item.get("provincia") if isinstance(item.get("provincia"), dict) else {}
        province_code = _dig(item, ("codigoProvincia", "idProvincia", "provinciaId"))
        if province_code is None:
            province_code = _dig(province, ("codigo", "id", "idProvincia"))
        station_code = _dig(item, ("codigoEstacion", "idEstacion", "estacion", "codigo", "id"))
        if isinstance(station_code, dict):
            station_code = _dig(station_code, ("codigo", "id"))
        latitude = _coordinate(_dig(item, ("latitud", "latitude", "lat")), latitude=True)
        longitude = _coordinate(_dig(item, ("longitud", "longitude", "lon", "lng")), latitude=False)
        active_value = _dig(item, ("activa", "active", "estado"))
        active = str(active_value).strip().lower() not in {"no", "false", "0", "inactiva", "inactive"}
        if province_code is None or station_code is None or latitude is None or longitude is None or not active:
            continue
        name = _dig(item, ("nombre", "nombreEstacion", "name")) or ""
        stations.append({
            "id": f"{province_code}:{station_code}",
            "province_code": str(province_code),
            "station_code": str(station_code),
            "name": str(name),
            "latitude": latitude,
            "longitude": longitude,
            "active": True,
        })
    return stations


def nearest_station(stations: list[dict[str, Any]], latitude: float, longitude: float) -> dict[str, Any] | None:
    """Devuelve la estación activa más cercana mediante distancia de Haversine."""
    if not stations:
        return None

    def distance(station: dict[str, Any]) -> float:
        lat1, lat2 = math.radians(latitude), math.radians(station["latitude"])
        dlat = lat2 - lat1
        dlon = math.radians(station["longitude"] - longitude)
        a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
        return 6371.0 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return min(stations, key=distance)


def fetch_daily(
    client: httpx.Client,
    station: dict[str, Any],
    start: date,
    end: date,
    requested_at: datetime,
) -> FetchResult:
    """Descarga el intervalo diario de una estación con ET₀ solicitado."""
    province = station["province_code"]
    code = station["station_code"]
    # La API pública RIA documenta el rango de fechas y el indicador de ET₀
    # como segmentos de la ruta para datos diarios.
    path = f"/datosdiarios/{province}/{code}/{start.isoformat()}/{end.isoformat()}/true"
    return _request(client, path, {}, station["id"], requested_at)


def _find_records(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [value for value in payload if isinstance(value, dict)]
    if isinstance(payload, dict):
        for key in ("datos", "datosDiarios", "content", "registros", "items"):
            nested = payload.get(key)
            if isinstance(nested, list):
                return [value for value in nested if isinstance(value, dict)]
        if _dig(payload, ("fecha", "date", "dia")) is not None:
            return [payload]
        for nested in payload.values():
            if isinstance(nested, (dict, list)):
                records = _find_records(nested)
                if records:
                    return records
    return []


def _record_date(record: dict[str, Any]) -> date | None:
    value = _dig(record, ("fecha", "date", "dia"))
    if isinstance(value, (int, float)):
        # Algunas versiones serializan java.util.Date como epoch milisegundos.
        try:
            return datetime.fromtimestamp(float(value) / 1000, tz=timezone.utc).date()
        except (OverflowError, OSError, ValueError):
            return None
    if not isinstance(value, str):
        return None
    text = value.strip()
    for candidate in (text[:10], text):
        try:
            return date.fromisoformat(candidate)
        except ValueError:
            continue
    for pattern in ("%d/%m/%Y", "%Y%m%d"):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    return None


def normalize(result: FetchResult, parcel_id: int, station_id: str) -> list[dict[str, Any]]:
    """Normaliza campos diarios de RIA y conserva fechas de calendario andaluzas."""
    payload = result.json()
    records = _find_records(payload)
    rows: list[dict[str, Any]] = []
    for record in records:
        local_day = _record_date(record)
        if local_day is None:
            continue
        start_local = datetime.combine(local_day, time.min, tzinfo=LOCAL_ZONE)
        end_local = datetime.combine(local_day + timedelta(days=1), time.min, tzinfo=LOCAL_ZONE)
        valid_from = start_local.astimezone(timezone.utc)
        valid_to = end_local.astimezone(timezone.utc)
        for source_variable, (variable, unit, measurement_kind, aliases) in FIELDS.items():
            source_field = _source_field(record, aliases)
            raw_value = record.get(source_field) if source_field is not None else None
            value = finite_number(raw_value)
            if value is None:
                continue
            rows.append({
                "source": "ifapa_ria",
                "point_id": station_id,
                "parcel_id": parcel_id,
                "variable": variable,
                "source_variable": source_field or source_variable,
                "value": value,
                "unit": unit,
                "source_unit": unit,
                "valid_from": valid_from,
                "valid_to": valid_to,
                "local_date": local_day.isoformat(),
                "resolution_seconds": int((valid_to - valid_from).total_seconds()),
                "data_kind": "observation",
                "measurement_kind": measurement_kind,
                "issued_at": None,
            })
    return rows

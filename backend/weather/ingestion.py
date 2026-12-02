"""Orquestación y almacenamiento idempotente de fuentes meteorológicas."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import date, datetime, timedelta, timezone
from math import asin, cos, radians, sin, sqrt
from typing import Any

import httpx
from sqlmodel import Session, select

from backend import config, db
from backend.models import Parcel, ParcelRiaStation, RiaStation, WeatherFetch, WeatherObservation
from backend.weather.common import FetchResult, SourceError, stable_hash
from backend.weather.sources import ifapa, open_meteo

logger = logging.getLogger(__name__)
HTTP_TIMEOUT = 30.0
ARCHIVE_DAYS = 7
RIA_DAYS = 14
FORECAST_DAYS = 7
FETCH_INTERVAL_SECONDS = 6 * 60 * 60


def _persist_fetch(session: Session, result: FetchResult, error: str | None = None) -> WeatherFetch:
    row = WeatherFetch(
        source=result.source,
        endpoint=result.endpoint,
        request_params=json.dumps(result.params, ensure_ascii=False, sort_keys=True),
        requested_at=result.requested_at,
        status_code=result.status_code or None,
        content_type=result.content_type,
        response_body=result.body,
        response_sha256=result.sha256,
        scope=result.scope,
        error=error,
    )
    session.add(row)
    session.flush()
    return row


def _persist_observations(
    session: Session,
    fetch: WeatherFetch,
    observations: list[dict[str, Any]],
) -> int:
    inserted = 0
    for values in observations:
        key = stable_hash(
            values["source"], values["point_id"], values.get("parcel_id"),
            values["variable"], values["valid_from"], values["data_kind"], values.get("issued_at"),
        )
        existing = session.exec(
            select(WeatherObservation).where(WeatherObservation.observation_key == key)
        ).first()
        if existing is None:
            session.add(WeatherObservation(observation_key=key, fetch_id=fetch.id, **values))
            inserted += 1
        else:
            # IFAPA puede corregir datos históricos. Se mantiene la respuesta vieja
            # en bruto y el registro normalizado refleja la corrección más reciente.
            for name, value in values.items():
                setattr(existing, name, value)
            existing.fetch_id = fetch.id
            session.add(existing)
    return inserted


def _save_success(
    session: Session,
    result: FetchResult,
    normalizer,
    *normalizer_args: Any,
) -> int:
    fetch = _persist_fetch(session, result)
    try:
        observations = normalizer(result, *normalizer_args)
        if not observations:
            raise ValueError("La respuesta no contiene valores normalizables")
    except (ValueError, KeyError, TypeError) as error:
        fetch.error = f"Respuesta conservada, pero no se pudo normalizar: {error}"
        session.add(fetch)
        session.commit()
        logger.exception("No se pudo normalizar la respuesta de %s", result.source)
        return 0
    count = _persist_observations(session, fetch, observations)
    session.commit()
    return count


def _save_error(session: Session, error: SourceError) -> None:
    _persist_fetch(session, error.result, str(error))
    session.commit()
    logger.warning("Error de fuente %s (%s): %s", error.result.source, error.result.scope, error)


def _is_fresh(
    session: Session,
    source: str,
    scope: str,
    endpoint_fragment: str,
    now: datetime,
    max_age: timedelta,
) -> bool:
    """Evita repetir descargas idénticas con más frecuencia que la fuente."""
    recent = session.exec(
        select(WeatherFetch.id).where(
            WeatherFetch.source == source,
            WeatherFetch.scope == scope,
            WeatherFetch.status_code >= 200,
            WeatherFetch.status_code < 300,
            WeatherFetch.requested_at >= now - max_age,
            WeatherFetch.endpoint.contains(endpoint_fragment),
            WeatherFetch.error.is_(None),
        ).limit(1)
    ).first()
    return recent is not None


def _distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distancia en línea recta sobre la esfera terrestre (Haversine)."""
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    value = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return 6371.0 * 2 * asin(sqrt(value))


def _save_station_catalog(session: Session, result: FetchResult) -> list[dict[str, Any]]:
    fetch = _persist_fetch(session, result)
    try:
        stations = ifapa.parse_stations(result.json())
    except (ValueError, TypeError) as error:
        fetch.error = f"Catálogo conservado, pero no se pudo interpretar: {error}"
        session.add(fetch)
        session.commit()
        logger.exception("No se pudo interpretar el catálogo RIA")
        return []
    if not stations:
        fetch.error = "Catálogo conservado, pero no contiene estaciones activas con coordenadas reconocibles"
        session.add(fetch)
        session.commit()
        logger.error(fetch.error)
        return []
    for existing in session.exec(select(RiaStation)).all():
        existing.active = False
        session.add(existing)
    for station_data in stations:
        station = session.get(RiaStation, station_data["id"])
        if station is None:
            session.add(RiaStation(**station_data))
        else:
            for name, value in station_data.items():
                setattr(station, name, value)
            station.updated_at = result.requested_at
            session.add(station)
    session.commit()
    return stations


def _assign_nearest_stations(
    session: Session,
    parcels: list[Parcel],
    stations: list[dict[str, Any]],
) -> dict[int, dict[str, Any]]:
    assignments: dict[int, dict[str, Any]] = {}
    for parcel in parcels:
        if parcel.id is None or parcel.lat is None or parcel.lon is None:
            continue
        station = ifapa.nearest_station(stations, parcel.lat, parcel.lon)
        if station is None:
            continue
        distance = _distance_km(parcel.lat, parcel.lon, station["latitude"], station["longitude"])
        assignment = session.get(ParcelRiaStation, parcel.id)
        if assignment is None:
            assignment = ParcelRiaStation(parcel_id=parcel.id, station_id=station["id"], distance_km=distance)
        else:
            assignment.station_id = station["id"]
            assignment.distance_km = distance
            assignment.assigned_at = datetime.now(timezone.utc)
        session.add(assignment)
        assignments[parcel.id] = station
    session.commit()
    return assignments


def ingest_all(session: Session, now: datetime | None = None) -> dict[str, int]:
    """Ingiere Open-Meteo por parcela e IFAPA por estación RIA más cercana.

    Los fallos de una fuente se guardan y no impiden continuar con las demás
    parcelas ni con el otro proveedor.
    """
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    parcels = session.exec(select(Parcel).where(Parcel.lat.is_not(None), Parcel.lon.is_not(None))).all()
    totals = {"open_meteo_observations": 0, "ifapa_ria_observations": 0, "failures": 0}
    if not parcels:
        return totals

    archive_end = now.date() - timedelta(days=1)
    archive_start = archive_end - timedelta(days=ARCHIVE_DAYS - 1)
    ria_start = now.date() - timedelta(days=RIA_DAYS)
    ria_end = now.date() - timedelta(days=1)  # la RIA publica datos diarios con retraso

    with httpx.Client(timeout=HTTP_TIMEOUT) as client:
        for parcel in parcels:
            if parcel.id is None or parcel.lat is None or parcel.lon is None:
                continue
            point_id = f"{parcel.lat:.4f},{parcel.lon:.4f}"
            for fetcher, kind, fragment, max_age in (
                (lambda: open_meteo.fetch_archive(client, parcel.lat, parcel.lon, archive_start, archive_end, now), "reanalysis", "/v1/archive?", timedelta(hours=24)),
                (lambda: open_meteo.fetch_forecast(client, parcel.lat, parcel.lon, FORECAST_DAYS, now), "forecast", "/v1/forecast?", timedelta(hours=6)),
            ):
                if _is_fresh(session, "open_meteo", point_id, fragment, now, max_age):
                    continue
                try:
                    result = fetcher()
                    totals["open_meteo_observations"] += _save_success(
                        session, result, open_meteo.normalize, parcel.id, point_id, kind
                    )
                except SourceError as error:
                    _save_error(session, error)
                    totals["failures"] += 1
                except Exception:
                    session.rollback()
                    logger.exception("Fallo ingiriendo Open-Meteo para la parcela %s", parcel.id)
                    totals["failures"] += 1

        try:
            if _is_fresh(session, "ifapa_ria", "catalog", "/estaciones", now, timedelta(hours=24)):
                stations = [
                    {
                        "id": station.id,
                        "province_code": station.province_code,
                        "station_code": station.station_code,
                        "name": station.name,
                        "latitude": station.latitude,
                        "longitude": station.longitude,
                        "active": station.active,
                    }
                    for station in session.exec(select(RiaStation).where(RiaStation.active.is_(True))).all()
                ]
            else:
                catalog_result = ifapa.fetch_stations(client, now)
                stations = _save_station_catalog(session, catalog_result)
        except SourceError as error:
            _save_error(session, error)
            totals["failures"] += 1
            stations = []
        except Exception:
            session.rollback()
            logger.exception("Fallo al consultar el catálogo IFAPA RIA")
            totals["failures"] += 1
            stations = []

        assignments = _assign_nearest_stations(session, parcels, stations)
        unique_stations = {station["id"]: station for station in assignments.values()}
        for station in unique_stations.values():
            if _is_fresh(session, "ifapa_ria", station["id"], "/datosdiarios/", now, timedelta(hours=12)):
                continue
            try:
                result = ifapa.fetch_daily(client, station, ria_start, ria_end, now)
                totals["ifapa_ria_observations"] += _save_success(
                    session, result, ifapa.normalize, None, station["id"]
                )
            except SourceError as error:
                _save_error(session, error)
                totals["failures"] += 1
            except Exception:
                session.rollback()
                logger.exception("Fallo ingiriendo IFAPA RIA estación %s", station["id"])
                totals["failures"] += 1
    return totals


def run_once() -> dict[str, int]:
    """Ejecuta una ronda con la base configurada para la aplicación."""
    with Session(db.engine) as session:
        return ingest_all(session)


async def vigilar(cada_segundos: int = FETCH_INTERVAL_SECONDS) -> None:
    """Actualiza el histórico de fuentes en segundo plano cada seis horas."""
    while True:
        try:
            result = await asyncio.to_thread(run_once)
            logger.info("Ronda meteorológica completada: %s", result)
        except Exception:
            logger.exception("Falló la ronda de ingesta meteorológica")
        await asyncio.sleep(cada_segundos)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    db.init_db()
    print(json.dumps(run_once(), ensure_ascii=False, indent=2))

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
from backend.models import Parcel, ParcelRiaStation, RiaStation, Sensor, SensorData, WeatherFetch, WeatherObservation
from backend.organization import default_holding
from backend.weather.common import FetchResult, SourceError, finite_number, parse_datetime, stable_hash
from backend.weather.sources import ifapa, open_meteo, tilth


logger = logging.getLogger(__name__)
HTTP_TIMEOUT = 30.0
ARCHIVE_DAYS = 7
RIA_DAYS = 14
FORECAST_DAYS = 7
FETCH_INTERVAL_SECONDS = 15 * 60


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


def _dashboard_timestamp(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None

    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))

        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)

        return dt.astimezone(timezone.utc)

    except ValueError:
        return None


def _sync_dashboard(session: Session, result: FetchResult) -> tuple[list[Parcel], int, int]:
    """Persiste la respuesta de Tilth y sincroniza parcelas, sensores y últimas lecturas."""
    fetch = _persist_fetch(session, result)
    try:
        payload = result.json()
        dashboard_parcels = tilth.dashboard_parcels(payload)
    except (ValueError, TypeError) as error:
        fetch.error = f"Respuesta conservada, pero dashboard inválido: {error}"
        session.add(fetch)
        session.commit()
        raise ValueError(fetch.error) from error

    generated_at = payload.get("generated_at")
    parcels: list[Parcel] = []
    observations: list[dict[str, Any]] = []
    readings_synced = 0
    holding = default_holding(session) if dashboard_parcels else None

    for parcel_data in dashboard_parcels:
        parcel_id_value = finite_number(parcel_data.get("id"))
        parcel_name = parcel_data.get("name")
        if parcel_id_value is None or not parcel_id_value.is_integer() or not isinstance(parcel_name, str):
            logger.warning("Se omite una parcela sin id entero o nombre en el dashboard Tilth")
            continue
        parcel_id = int(parcel_id_value)
        parcel = session.get(Parcel, parcel_id)
        if holding is None or (parcel is not None and parcel.holding_id != holding.id):
            continue
        if parcel is None:
            parcel = Parcel(id=parcel_id, name=parcel_name, holding_id=holding.id)

        parcel.name = parcel_name
        for field in ("location", "zone", "photo_url", "area_ha", "lat", "lon", "crop", "soil_type", "kc", "indoor_cover"):
            if field not in parcel_data:
                continue
            value = parcel_data[field]
            if value is None and field not in {"photo_url", "area_ha", "lat", "lon"}:
                continue
            if field in {"area_ha", "lat", "lon", "kc"} and value is not None:
                value = finite_number(value)
                if value is None:
                    continue
            if field == "indoor_cover":
                value = bool(value)
            setattr(parcel, field, value)
        polygon = parcel_data.get("polygon")
        if polygon is not None:
            parcel.polygon = json.dumps(polygon, ensure_ascii=False)
        session.add(parcel)
        session.flush()
        parcels.append(parcel)

        parcel_sensors = parcel_data.get("sensors", [])
        if not isinstance(parcel_sensors, list):
            logger.warning("La parcela %s trae 'sensors' con un formato no válido", parcel_id)
            continue
        for sensor_data in parcel_sensors:
            if not isinstance(sensor_data, dict):
                continue
            sensor_id = sensor_data.get("id")
            sensor_type = sensor_data.get("type")
            unit = sensor_data.get("unit")
            if not all(isinstance(value, str) and value for value in (sensor_id, sensor_type, unit)):
                logger.warning("Se omite un sensor incompleto de la parcela %s", parcel_id)
                continue
            sensor = session.get(Sensor, sensor_id)
            if sensor is not None and sensor.parcel_id != parcel_id:
                continue
            if sensor is None:
                sensor = Sensor(id=sensor_id, parcel_id=parcel_id, type=sensor_type, unit=unit)
            sensor.parcel_id = parcel_id
            sensor.type = sensor_type
            sensor.unit = unit
            for field in ("description", "threshold_low", "threshold_high", "range_low", "range_high"):
                if field in sensor_data:
                    value = sensor_data[field]
                    if field in {"threshold_low", "threshold_high", "range_low", "range_high"} and value is not None:
                        value = finite_number(value)
                        if value is None:
                            continue
                    if field == "description" and value is None:
                        continue
                    setattr(sensor, field, value)
            session.add(sensor)
            session.flush()

            last_reading = sensor_data.get("last")
            if not isinstance(last_reading, dict):
                continue
            reading_time = _dashboard_timestamp(last_reading.get("timestamp"))
            reading_value = finite_number(last_reading.get("value"))
            if reading_time is None or reading_value is None:
                continue
            reading_unit = str(last_reading.get("unit") or unit)
            reading_db_time = reading_time.replace(tzinfo=timezone.utc)
            raw_reading = json.dumps({
                "source": "tilth_dashboard",
                "parcel_id": parcel_id,
                "sensor_id": sensor_id,
                "dashboard_generated_at": generated_at,
                "reading": last_reading,
            }, ensure_ascii=False)
            stored_reading = session.exec(
                select(SensorData).where(
                    SensorData.sensor_id == sensor_id,
                    SensorData.timestamp == reading_db_time,
                )
            ).first()
            if stored_reading is None:
                session.add(SensorData(
                    sensor_id=sensor_id,
                    timestamp=reading_db_time,
                    value=reading_value,
                    raw=raw_reading,
                ))
                readings_synced += 1
            elif stored_reading.raw and '"source": "tilth_dashboard"' in stored_reading.raw:
                stored_reading.value = reading_value
                stored_reading.raw = raw_reading
                session.add(stored_reading)

            observations.append({
                "source": "tilth_dashboard",
                "point_id": f"parcel:{parcel_id}/sensor:{sensor_id}",
                "parcel_id": parcel_id,
                "variable": sensor_type,
                "source_variable": sensor_id,
                "value": reading_value,
                "unit": reading_unit,
                "source_unit": reading_unit,
                "valid_from": reading_time,
                "valid_to": None,
                "local_date": None,
                "resolution_seconds": 0,
                "data_kind": "observation",
                "measurement_kind": "reported_by_tilth",
                "issued_at": None,
            })

    observation_count = _persist_observations(session, fetch, observations) if observations else 0
    session.commit()
    return parcels, observation_count, readings_synced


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
    """Sincroniza Tilth y después ingiere Open-Meteo e IFAPA RIA.

    Las parcelas y últimas lecturas proceden del dashboard remoto. La base local
    es destino de persistencia y caché de metadatos, no fuente de parcelas.
    """
    logger.info(f"Iniciando ronda de ingesta meteorológica")
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    totals = {
        "tilth_sensor_observations": 0,
        "sensor_readings_saved": 0,
        "parcels_synced": 0,
        "open_meteo_observations": 0,
        "ifapa_ria_observations": 0,
        "failures": 0,
    }

    archive_end = now.date() - timedelta(days=1)
    archive_start = archive_end - timedelta(days=ARCHIVE_DAYS - 1)
    ria_start = now.date() - timedelta(days=RIA_DAYS)
    ria_end = now.date() - timedelta(days=1)  # la RIA publica datos diarios con retraso

    with httpx.Client(timeout=HTTP_TIMEOUT) as client:
        try:
            dashboard_result = tilth.fetch_dashboard(
                client,
                config.TILTH_API_URL,
                config.TILTH_API_KEY,
                now,
            )
            parcels, observation_count, reading_count = _sync_dashboard(session, dashboard_result)
            totals["tilth_sensor_observations"] = observation_count
            totals["sensor_readings_saved"] = reading_count
            totals["parcels_synced"] = len(parcels)
            logger.info(
                "Dashboard Tilth sincronizado: %d parcelas, %d lecturas nuevas",
                len(parcels), reading_count,
            )
        except SourceError as error:
            _save_error(session, error)
            totals["failures"] += 1
            logger.error("No se pudo obtener el dashboard Tilth; se omite la ronda meteorológica")
            return totals
        except Exception:
            session.rollback()
            logger.exception("Falló la sincronización del dashboard Tilth")
            totals["failures"] += 1
            return totals

        coordinate_parcels = [parcel for parcel in parcels if parcel.lat is not None and parcel.lon is not None]
        logger.info(
            "Parcelas recibidas: %d | Con coordenadas: %d",
            len(parcels), len(coordinate_parcels),
        )

        for parcel in coordinate_parcels:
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

        assignments = _assign_nearest_stations(session, coordinate_parcels, stations)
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
    """Actualiza el dashboard cada 15 minutos y clima según la cadencia de fuente."""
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


# para luego hacer peticiones a mi api localhost:
# import requests

# url = "http://localhost:11434/api/generate"

# data = {
#     "model": "qwen3:4b",
#     "prompt": "Explícame qué es el overfitting",
#     "stream": False
# }

# response = requests.post(url, json=data)

# print(response.json()["response"])

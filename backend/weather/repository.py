"""Consultas de observaciones normalizadas para una parcela."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import or_
from sqlmodel import Session, select

from backend.models import Parcel, ParcelRiaStation, WeatherObservation


def observations_for_parcel(
    session: Session,
    parcel_id: int,
    start: datetime,
    end: datetime,
    variable: str | None = None,
) -> list[WeatherObservation]:
    """Devuelve datos Open-Meteo del punto parcelario y datos de su estación RIA.

    El resultado mezcla únicamente resoluciones nativas; cada fila conserva
    `source`, `data_kind`, `measurement_kind` y `resolution_seconds`.
    """
    parcel = session.get(Parcel, parcel_id)
    if parcel is None or parcel.lat is None or parcel.lon is None:
        return []
    point_id = f"{parcel.lat:.4f},{parcel.lon:.4f}"
    conditions = [
        (WeatherObservation.source == "open_meteo")
        & (WeatherObservation.point_id == point_id)
        & (WeatherObservation.parcel_id == parcel_id)
    ]
    assignment = session.get(ParcelRiaStation, parcel_id)
    if assignment is not None:
        conditions.append(
            (WeatherObservation.source == "ifapa_ria")
            & (WeatherObservation.point_id == assignment.station_id)
        )
    query = select(WeatherObservation).where(
        WeatherObservation.valid_from >= start,
        WeatherObservation.valid_from <= end,
        or_(*conditions),
    )
    if variable:
        query = query.where(WeatherObservation.variable == variable)
    return session.exec(
        query.order_by(WeatherObservation.valid_from, WeatherObservation.source, WeatherObservation.variable)
    ).all()

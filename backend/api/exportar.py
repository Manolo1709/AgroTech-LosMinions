# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Descarga de las lecturas de una parcela en CSV, para abrirlas en Excel."""

import csv
import io
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlmodel import Session, select

from backend import config, db
from backend.access import require_parcel
from backend.api.deps import reader
from backend.db import get_session
from backend.models import Parcel, Sensor, SensorData

router = APIRouter(prefix="/api", tags=["exportar"])

MAX_DIAS = 31
CABECERA = ["fecha_utc", "sensor", "tipo", "unidad", "valor"]


def _fila(escritor, buffer, valores) -> str:
    escritor.writerow(valores)
    texto = buffer.getvalue()
    buffer.seek(0)
    buffer.truncate(0)
    return texto


def lineas(parcel_id: int, desde: datetime):
    """Genera el CSV por trozos. Separador «;» y coma decimal, para que Excel en español lo abra bien."""
    buffer = io.StringIO()
    escritor = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    yield "﻿" + _fila(escritor, buffer, CABECERA)
    with db.Session(db.engine) as session:
        consulta = (
            select(SensorData, Sensor)
            .join(Sensor, Sensor.id == SensorData.sensor_id)
            .where(Sensor.parcel_id == parcel_id, SensorData.timestamp >= desde)
            .order_by(SensorData.timestamp, Sensor.id)
        )
        for dato, sensor in session.exec(consulta).yield_per(2000):
            marca = dato.timestamp if dato.timestamp.tzinfo else dato.timestamp.replace(tzinfo=timezone.utc)
            yield _fila(
                escritor, buffer,
                [marca.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), sensor.id, sensor.type, sensor.unit, f"{dato.value:g}".replace(".", ",")],
            )


@router.get("/parcels/{parcel_id}/export.csv")
def exportar_csv(
    parcel_id: int,
    days: int = Query(7, ge=1, le=MAX_DIAS, description="Cuántos días hacia atrás"),
    session: Session = Depends(get_session),
    user=Depends(reader),
):
    """Todas las lecturas de la parcela de los últimos días, de la más antigua a la más reciente."""
    parcel = session.get(Parcel, parcel_id)
    if parcel is None:
        raise HTTPException(404, "Parcela no encontrada")
    require_parcel(session, user, parcel_id, demo=config.PUBLIC_READ)
    desde = datetime.now(timezone.utc) - timedelta(days=days)
    nombre = f"tilth-parcela-{parcel_id}-{datetime.now(timezone.utc):%Y%m%d}.csv"
    return StreamingResponse(
        lineas(parcel_id, desde),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
    )

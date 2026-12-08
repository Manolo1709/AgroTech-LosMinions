"""Exportacion CSV de las lecturas autorizadas de una parcela."""

import csv
import io
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlmodel import Session, select

from backend import config, db, services
from backend.access import require_parcel
from backend.api.deps import reader
from backend.models import Parcel, Sensor, SensorData

router = APIRouter(prefix="/api", tags=["exportar"])


def _cell(value: str) -> str:
    if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


def _lines(parcel_id: int, start: datetime):
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")

    def row(values):
        writer.writerow(values)
        line = buffer.getvalue()
        buffer.seek(0)
        buffer.truncate(0)
        return line

    yield "\ufeff" + row(["fecha_utc", "sensor", "tipo", "unidad", "valor"])
    with Session(db.engine) as session:
        query = select(SensorData, Sensor).join(Sensor).where(
            Sensor.parcel_id == parcel_id, SensorData.timestamp >= start,
        ).order_by(SensorData.timestamp, Sensor.id)
        for reading, sensor in session.exec(query).yield_per(2000):
            stamp = services.to_utc(reading.timestamp).strftime("%Y-%m-%d %H:%M:%S")
            yield row([stamp, _cell(sensor.id), _cell(sensor.type), _cell(sensor.unit), str(reading.value).replace(".", ",")])


@router.get("/parcels/{parcel_id}/export.csv")
def export_csv(parcel_id: int, days: int = Query(7, ge=1, le=31),
               session: Session = Depends(db.get_session), user=Depends(reader)):
    if session.get(Parcel, parcel_id) is None:
        raise HTTPException(404, "Parcela no encontrada")
    require_parcel(session, user, parcel_id, demo=config.PUBLIC_READ)
    now = datetime.now(timezone.utc)
    filename = f"tilth-parcela-{parcel_id}-{now:%Y%m%d}.csv"
    return StreamingResponse(_lines(parcel_id, now - timedelta(days=days)), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{filename}"'})

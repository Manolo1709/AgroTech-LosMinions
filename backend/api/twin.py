"""Relieve, ortofoto y colocacion de sensores del gemelo digital."""

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlmodel import Session, select

from backend import config, gemelo
from backend.access import require_parcel
from backend.api.deps import current_user, reader
from backend.db import get_session
from backend.mantenimiento import polygon_of
from backend.models import Parcel, Sensor
from backend.organization import lock_permissions
from backend.schemas import ApiInput

router = APIRouter(prefix="/api/parcels", tags=["gemelo"])


def _parcel_geometry(session, user, parcel_id, demo=False):
    parcel = session.get(Parcel, parcel_id)
    if parcel is None:
        raise HTTPException(404, "Parcela no encontrada")
    require_parcel(session, user, parcel_id, demo=demo)
    outline = gemelo.contorno_de(polygon_of(parcel), parcel.lat, parcel.lon)
    if outline is None:
        raise HTTPException(409, "La parcela no tiene posición en el mapa")
    return parcel, outline


@router.get("/{parcel_id}/gemelo")
def parcel_twin(parcel_id: int, sens: float = Query(1.0, ge=0.3, le=4.0),
                session: Session = Depends(get_session), user=Depends(reader)):
    parcel, outline = _parcel_geometry(session, user, parcel_id, demo=config.PUBLIC_READ)
    sensors = session.exec(select(Sensor).where(Sensor.parcel_id == parcel_id)).all()
    positions = {sensor.id: (sensor.lat, sensor.lon) for sensor in sensors
                 if sensor.lat is not None and sensor.lon is not None}
    try:
        return gemelo.escena(outline, parcel.crop, positions, sens)
    except gemelo.ServicioIGN as problem:
        raise HTTPException(502, str(problem)) from problem


@router.get("/{parcel_id}/gemelo/ortofoto")
def twin_orthophoto(parcel_id: int, ancho: int = Query(gemelo.TEXTURA_PX, ge=256, le=gemelo.TEXTURA_PX),
                    session: Session = Depends(get_session), user=Depends(reader)):
    _, outline = _parcel_geometry(session, user, parcel_id, demo=config.PUBLIC_READ)
    try:
        image = gemelo.ortofoto_jpeg(gemelo.Zona(outline), ancho)
    except gemelo.ServicioIGN as problem:
        raise HTTPException(502, str(problem)) from problem
    return Response(image, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


class SensorPosition(ApiInput):
    x: float
    z: float


@router.put("/{parcel_id}/gemelo/sensores/{sensor_id}")
def place_sensor(parcel_id: int, sensor_id: str, body: SensorPosition,
                 session: Session = Depends(get_session), user=Depends(current_user)):
    lock_permissions(session, user)
    require_parcel(session, user, parcel_id, "link_sensors")
    _, outline = _parcel_geometry(session, user, parcel_id)
    sensor = session.get(Sensor, sensor_id)
    if sensor is None or sensor.parcel_id != parcel_id:
        raise HTTPException(404, "Sensor no encontrado en esta parcela")
    zone = gemelo.Zona(outline)
    if not zone.dentro(body.x, body.z):
        raise HTTPException(422, "Coloca el sensor dentro del contorno")
    sensor.lat, sensor.lon = zone.latlon(body.x, body.z)
    session.add(sensor)
    session.commit()
    return {"id": sensor.id, "lat": sensor.lat, "lon": sensor.lon,
            "posicion": zone.posicion(sensor.lat, sensor.lon)}

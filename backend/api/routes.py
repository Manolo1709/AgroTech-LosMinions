# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rutas REST de la API (/api/...)."""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlmodel import Session, func, select

from backend import fotos, historial, limite, mapa, programados, riego, services, tiempo
from backend.mantenimiento import parcel_to_out
from backend.api.deps import current_user, reader, writer
from backend.db import get_session
from backend.live import broadcaster
from backend.models import Alert, Parcel, Sensor, User
from backend.schemas import (
    AlertOut,
    DashboardOut,
    DataIn,
    DataOut,
    DataPostOut,
    IrrigationDone,
    IrrigationIn,
    IrrigationOut,
    LogEntry,
    LogIn,
    LoginIn,
    MapOut,
    ParcelOut,
    SensorOut,
    SeriesOut,
    StatsOut,
    TokenOut,
    TrendOut,
)
from backend.security import create_token, verify_password

router = APIRouter(prefix="/api")


@router.get("/health", tags=["sistema"])
def health():
    return {"status": "ok"}


# --- Autenticación ---------------------------------------------------------


@router.post("/auth/login", response_model=TokenOut, tags=["auth"])
def login(body: LoginIn, request: Request, session: Session = Depends(get_session)):
    ip = limite.ip_real(request.client.host if request.client else "", request.headers)
    if segundos := limite.espera(ip):
        raise HTTPException(429, limite.mensaje_espera(segundos), {"Retry-After": str(segundos)})
    user = session.exec(select(User).where(User.username == body.username)).first()
    if user is None or not verify_password(body.password, user.password_hash):
        limite.anotar_fallo(ip)
        raise HTTPException(401, "Usuario o contraseña incorrectos")
    limite.anotar_acierto(ip)
    return TokenOut(access_token=create_token(user.username, user.role), role=user.role)


# --- Parcelas y sensores ---------------------------------------------------


@router.get("/parcels", response_model=list[ParcelOut], tags=["parcelas"])
def list_parcels(session: Session = Depends(get_session), _=Depends(reader)):
    counts = dict(
        session.exec(select(Sensor.parcel_id, func.count(Sensor.id)).group_by(Sensor.parcel_id)).all()
    )
    parcels = session.exec(select(Parcel).order_by(Parcel.id)).all()
    return [parcel_to_out(p, counts.get(p.id, 0)) for p in parcels]


@router.get("/parcels/{parcel_id}/photo", tags=["parcelas"], response_class=Response)
def parcel_photo(parcel_id: int, session: Session = Depends(get_session)):
    """Foto de la finca (o una ilustración si no tiene). Sin token para poder usarla en <img>."""
    p = session.get(Parcel, parcel_id)
    if p is None:
        raise HTTPException(404, "Parcela no encontrada")
    cab = {"Cache-Control": "no-cache"}
    f = fotos.leer(parcel_id)
    if f is None:
        return Response(fotos.ilustracion(p.crop, p.name), media_type="image/svg+xml", headers=cab)
    return Response(f[0], media_type=f[1], headers={**cab, "X-Content-Type-Options": "nosniff"})


@router.get("/parcels/{parcel_id}/log", response_model=list[LogEntry], tags=["parcelas"])
def parcel_log(parcel_id: int, limit: int = Query(100, ge=1, le=500), session: Session = Depends(get_session), _=Depends(reader)):
    """Diario de la parcela: notas, riegos y avisos, lo más reciente primero."""
    if session.get(Parcel, parcel_id) is None:
        raise HTTPException(404, "Parcela no encontrada")
    return historial.historial(session, parcel_id, limit)


@router.post("/parcels/{parcel_id}/log", response_model=LogEntry, status_code=201, tags=["parcelas"])
def add_log(parcel_id: int, body: LogIn, session: Session = Depends(get_session), user: User = Depends(writer)):
    if session.get(Parcel, parcel_id) is None:
        raise HTTPException(404, "Parcela no encontrada")
    return historial.apuntar(session, parcel_id, body, user)


@router.delete("/parcels/{parcel_id}/log/{event_id}", status_code=204, tags=["parcelas"])
def delete_log(parcel_id: int, event_id: int, session: Session = Depends(get_session), user: User = Depends(current_user)):
    if user.role != "admin":
        raise HTTPException(403, "Solo el administrador puede borrar apuntes")
    if not historial.borrar(session, parcel_id, event_id):
        raise HTTPException(404, "Apunte no encontrado")


def _riego(fn, *a, **k):
    try:
        return fn(*a, **k)
    except programados.ErrorRiego as e:
        raise HTTPException(e.status, e.detail)


@router.get("/parcels/{parcel_id}/irrigations", response_model=list[IrrigationOut], tags=["riego"])
def list_irrigations(parcel_id: int, session: Session = Depends(get_session), _=Depends(reader)):
    """Riegos programados de la parcela: primero los pendientes, luego los últimos cerrados."""
    if session.get(Parcel, parcel_id) is None:
        raise HTTPException(404, "Parcela no encontrada")
    return programados.listar(session, parcel_id)


@router.post("/parcels/{parcel_id}/irrigations", response_model=IrrigationOut, status_code=201, tags=["riego"])
def schedule_irrigation(parcel_id: int, body: IrrigationIn, session: Session = Depends(get_session), user: User = Depends(writer)):
    return _riego(programados.programar, session, parcel_id, body, user)


@router.get("/parcels/{parcel_id}/irrigations/due", response_model=list[IrrigationOut], tags=["riego"])
def due_irrigations(parcel_id: int, session: Session = Depends(get_session), _user: User = Depends(writer)):
    """Para la válvula: los riegos que ya le tocan a esta parcela."""
    if session.get(Parcel, parcel_id) is None:
        raise HTTPException(404, "Parcela no encontrada")
    return programados.pendientes_ya(session, parcel_id)


@router.post("/irrigations/{irrigation_id}/done", response_model=IrrigationOut, tags=["riego"])
def irrigation_done(irrigation_id: int, body: IrrigationDone = IrrigationDone(), session: Session = Depends(get_session), user: User = Depends(writer)):
    return _riego(programados.hecho, session, irrigation_id, body, user)


@router.delete("/irrigations/{irrigation_id}", status_code=204, tags=["riego"])
def cancel_irrigation(irrigation_id: int, session: Session = Depends(get_session), _user: User = Depends(writer)):
    _riego(programados.cancelar, session, irrigation_id)


@router.get("/parcels/{parcel_id}/sensors", response_model=list[SensorOut], tags=["parcelas"])
def parcel_sensors(parcel_id: int, session: Session = Depends(get_session), _=Depends(reader)):
    if session.get(Parcel, parcel_id) is None:
        raise HTTPException(404, "Parcela no encontrada")
    return session.exec(select(Sensor).where(Sensor.parcel_id == parcel_id).order_by(Sensor.id)).all()


@router.get("/parcels/{parcel_id}/series", response_model=SeriesOut, tags=["datos"])
def parcel_series(
    parcel_id: int,
    date_from: Optional[datetime] = Query(None, alias="from", description="ISO 8601. Por defecto, 24 h antes de 'to'"),
    date_to: Optional[datetime] = Query(None, alias="to", description="ISO 8601. Por defecto, ahora. Puede ser futuro (previsión)"),
    points: int = Query(300, ge=20, le=1000, description="Tramos aproximados: al acercar el zoom los tramos se afinan"),
    sensors: Optional[str] = Query(None, description="Ids separados por comas; por defecto, todos"),
    weather: bool = Query(True, description="Incluir el tiempo exterior (Open-Meteo)"),
    session: Session = Depends(get_session),
    _=Depends(reader),
):
    """Todos los sensores de la parcela en una sola llamada, para una gráfica con zoom."""
    parcel = session.get(Parcel, parcel_id)
    if parcel is None:
        raise HTTPException(404, "Parcela no encontrada")
    try:
        return services.series(
            session, parcel, date_from, date_to, points,
            [s for s in sensors.split(",") if s] if sensors else None, weather,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.get("/parcels/{parcel_id}/weather", response_model=list[tiempo.DiaTiempo], tags=["riego"])
def parcel_weather(
    parcel_id: int,
    days: int = Query(7, ge=1, le=16),
    session: Session = Depends(get_session),
    _=Depends(reader),
):
    """Previsión diaria del tiempo en la posición de la parcela (Open-Meteo)."""
    parcel = session.get(Parcel, parcel_id)
    if parcel is None:
        raise HTTPException(404, "Parcela no encontrada")
    if parcel.lat is None or parcel.lon is None:
        raise HTTPException(409, "La parcela no tiene posición en el mapa")
    dias = tiempo.semana(parcel.lat, parcel.lon, days)
    if dias is None:
        raise HTTPException(503, "No se pudo consultar el tiempo")
    return dias


@router.get("/parcels/{parcel_id}/irrigation", response_model=riego.RiegoOut, tags=["riego"])
def parcel_irrigation(parcel_id: int, session: Session = Depends(get_session), _=Depends(reader)):
    """Recomendación de riego: previsión de Open-Meteo, cultivo (kc) y humedad del suelo."""
    parcel = session.get(Parcel, parcel_id)
    if parcel is None:
        raise HTTPException(404, "Parcela no encontrada")
    return riego.recomendar(session, parcel)


def _sensor_or_404(session: Session, sensor_id: str) -> Sensor:
    sensor = session.get(Sensor, sensor_id)
    if sensor is None:
        raise HTTPException(404, "Sensor no encontrado")
    return sensor


# --- Datos de sensores -----------------------------------------------------


@router.post("/sensors/{sensor_id}/data", response_model=DataPostOut, status_code=201, tags=["datos"])
async def post_data(
    sensor_id: str,
    body: DataIn,
    session: Session = Depends(get_session),
    _user: User = Depends(writer),
):
    """Recibe una lectura de un sensor (dispositivo real o simulador)."""
    sensor = _sensor_or_404(session, sensor_id)
    motivo = services.validar_lectura(sensor, body.value, body.timestamp)
    if motivo:
        raise HTTPException(422, motivo)
    row, alert = services.add_reading(session, sensor, body.value, body.timestamp, body.raw)
    out = DataPostOut(
        data=services.data_out(row, sensor),
        alert=services.alert_out(alert, sensor) if alert else None,
    )
    await broadcaster.publish(sensor.parcel_id, {"event": "data", **out.model_dump()})
    return out


@router.get("/sensors/{sensor_id}/data", response_model=list[DataOut], tags=["datos"])
def get_data(
    sensor_id: str,
    date_from: Optional[datetime] = Query(None, alias="from", description="ISO 8601, p. ej. 2026-11-19T00:00:00Z"),
    date_to: Optional[datetime] = Query(None, alias="to", description="ISO 8601"),
    limit: int = Query(100, ge=1, le=5000),
    session: Session = Depends(get_session),
    _=Depends(reader),
):
    """Histórico de un sensor, de la lectura más reciente a la más antigua."""
    sensor = _sensor_or_404(session, sensor_id)
    return services.history(session, sensor, date_from, date_to, limit)


@router.get("/sensors/{sensor_id}/stats", response_model=StatsOut, tags=["datos"])
def get_stats(
    sensor_id: str,
    interval: str = Query("hour", pattern="^(hour|day)$", description="Agrupar por hora o por día (UTC)"),
    date_from: Optional[datetime] = Query(None, alias="from", description="ISO 8601. Por defecto 48 h (hour) o 30 días (day) antes de 'to'"),
    date_to: Optional[datetime] = Query(None, alias="to", description="ISO 8601. Por defecto, ahora"),
    session: Session = Depends(get_session),
    _=Depends(reader),
):
    """Media, mínimo y máximo por hora o por día, para gráficas de más de 6 horas."""
    sensor = _sensor_or_404(session, sensor_id)
    try:
        return services.stats(session, sensor, interval, date_from, date_to)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.get("/sensors/{sensor_id}/trend", response_model=TrendOut, tags=["datos"])
def get_trend(
    sensor_id: str,
    hours: int = Query(6, ge=1, le=72, description="Horas hacia atrás"),
    session: Session = Depends(get_session),
    _=Depends(reader),
):
    """Datos de la tarjeta de sensor: 12 puntos de las últimas horas, cuánto ha cambiado y el rango bueno."""
    return services.trend(session, _sensor_or_404(session, sensor_id), hours)


# --- Resumen y alertas -----------------------------------------------------


@router.get("/dashboard", response_model=DashboardOut, tags=["resumen"])
def get_dashboard(session: Session = Depends(get_session), _=Depends(reader)):
    services.check_stale(session)
    return services.dashboard(session)


@router.get("/map", response_model=MapOut, tags=["resumen"])
def get_map(session: Session = Depends(get_session), _=Depends(reader)):
    """Contornos, estado y sensores colocados de todas las parcelas, para el mapa general."""
    return mapa.mapa(session)


@router.get("/alerts", response_model=list[AlertOut], tags=["alertas"])
def list_alerts(
    acknowledged: Optional[bool] = None,
    limit: int = Query(100, ge=1, le=1000),
    session: Session = Depends(get_session),
    _=Depends(reader),
):
    services.check_stale(session)
    q = select(Alert, Sensor).join(Sensor, Sensor.id == Alert.sensor_id)
    if acknowledged is not None:
        q = q.where(Alert.acknowledged == acknowledged)
    q = q.order_by(Alert.timestamp.desc()).limit(limit)
    return [services.alert_out(a, sensor) for a, sensor in session.exec(q)]


@router.post("/alerts/ack-all", tags=["alertas"])
def ack_all_alerts(parcel_id: Optional[int] = None, session: Session = Depends(get_session), _user: User = Depends(writer)):
    """Marca como vistos todos los avisos abiertos (o los de una parcela)."""
    q = select(Alert).where(Alert.acknowledged == False)  # noqa: E712
    if parcel_id is not None:
        q = q.where(Alert.sensor_id.in_(select(Sensor.id).where(Sensor.parcel_id == parcel_id)))
    abiertos = session.exec(q).all()
    for a in abiertos:
        a.acknowledged = True
        session.add(a)
    session.commit()
    return {"acknowledged": len(abiertos)}


@router.post("/alerts/{alert_id}/ack", response_model=AlertOut, tags=["alertas"])
def ack_alert(alert_id: int, session: Session = Depends(get_session), _user: User = Depends(writer)):
    alert = session.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(404, "Alerta no encontrada")
    alert.acknowledged = True
    session.add(alert)
    session.commit()
    session.refresh(alert)
    sensor = session.get(Sensor, alert.sensor_id)
    return services.alert_out(alert, sensor)


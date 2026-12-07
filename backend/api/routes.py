# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rutas REST de la API (/api/...)."""

from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy import and_, or_
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, func, select

from backend import config, field_insights, historial, limite, mapa, programados, riego, services, texto, tiempo
from backend.access import ROLE_RANK, parcel_rank, parcel_ranks, permissions, require_parcel, revoke_session, visible_parcels
from backend.authentication import authenticate
from backend.mantenimiento import parcel_to_out
from backend.api.deps import M2MPrincipal, bearer, dashboard_access, m2m_only, current_user, reader
from backend.organization import lock_permissions
from backend.db import get_session
from backend.live import broadcaster
from backend.models import Alert, AlertSeen, Parcel, ParcelTreatment, ScheduledIrrigation, Sensor, User
from backend.ml_predictions import predictions_for_parcels
from backend.schemas import (
    AgendaOut,
    AlertOut,
    MLPredictionsOut,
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
    TreatmentIn,
    TreatmentOut,
)
from backend.security import create_token

router = APIRouter(prefix="/api")


class ArduinoReadingsIn(BaseModel):
    parcel_id: int
    temperature_c: float = Field(ge=-40, le=70)
    humidity_percent: float = Field(ge=0, le=100)
    light_raw: float = Field(ge=0, le=200000)


@router.post("/m2m/arduino/readings", status_code=201, tags=["sensores reales"])
async def post_arduino_readings(
    body: ArduinoReadingsIn,
    session: Session = Depends(get_session),
    _service: M2MPrincipal = Depends(m2m_only),
):
    """Guarda únicamente los tres canales Arduino de la parcela datos-reales."""
    parcel = session.get(Parcel, body.parcel_id)
    if (parcel is None or parcel.name.strip().casefold() != "datos-reales"
            or parcel.id not in visible_parcels(session, None, demo=True)):
        raise HTTPException(404, "La parcela datos-reales no existe")
    channels = (
        ("temperatura", body.temperature_c, "°C", "Temperatura ambiental"),
        ("humedad_ambiente", body.humidity_percent, "%", "Humedad ambiental"),
        ("luminosidad", body.light_raw, "ADC", "Lectura bruta del canal de luz Arduino"),
    )
    saved = []
    for kind, value, unit, description in channels:
        sensor_id = f"arduino-{parcel.id}-{kind}"
        sensor = session.get(Sensor, sensor_id)
        if sensor is not None and sensor.parcel_id != parcel.id:
            raise HTTPException(409, "El identificador del canal Arduino ya está en uso")
        if sensor is None:
            sensor = Sensor(id=sensor_id, parcel_id=parcel.id, type=kind, unit=unit, description=description,
                            expected_seconds=30)
            session.add(sensor)
            session.flush()
        if reason := services.validar_lectura(sensor, value):
            raise HTTPException(422, reason)
        row, _alert = services.add_reading(session, sensor, value, raw={"source": "arduino"})
        saved.append({"sensor_id": sensor.id, "timestamp": row.timestamp.isoformat(), "value": row.value, "unit": unit})
    return {"parcel": parcel.name, "readings": saved}


@router.get("/health", tags=["sistema"])
def health():
    return {"status": "ok"}


# --- Autenticación ---------------------------------------------------------


@router.post("/auth/login", response_model=TokenOut, tags=["auth"])
def login(body: LoginIn, request: Request, session: Session = Depends(get_session)):
    ip = limite.ip_real(request.client.host if request.client else "", request.headers)
    user, segundos = authenticate(session, body.username, body.password, ip)
    if segundos:
        raise HTTPException(429, limite.mensaje_espera(segundos), {"Retry-After": str(segundos)})
    if user is None:
        raise HTTPException(401, "Usuario o contraseña incorrectos")
    return TokenOut(access_token=create_token(user), role=user.role)


@router.post("/auth/logout", status_code=204, tags=["auth"])
def logout(creds: HTTPAuthorizationCredentials = Depends(bearer), session: Session = Depends(get_session),
           _user: User = Depends(current_user)):
    revoke_session(session, creds.credentials)


# --- Parcelas y sensores ---------------------------------------------------


@router.get("/parcels", response_model=list[ParcelOut], tags=["parcelas"])
def list_parcels(session: Session = Depends(get_session), user=Depends(reader)):
    counts = dict(
        session.exec(select(Sensor.parcel_id, func.count(Sensor.id)).group_by(Sensor.parcel_id)).all()
    )
    ranks = parcel_ranks(session, user, demo=config.PUBLIC_READ)
    roles = {rank: role for role, rank in ROLE_RANK.items()}
    parcels = session.exec(select(Parcel).where(Parcel.id.in_(ranks)).order_by(Parcel.id)).all()
    return [parcel_to_out(p, counts.get(p.id, 0)).model_copy(update={"role": roles[ranks[p.id]]}) for p in parcels]


@router.get("/parcels/{parcel_id}/permissions", tags=["parcelas"])
def parcel_permissions(parcel_id: int, session: Session = Depends(get_session), user=Depends(reader)):
    require_parcel(session, user, parcel_id, demo=config.PUBLIC_READ)
    return permissions(session, user, parcel_id)


@router.get("/parcels/{parcel_id}/log", response_model=list[LogEntry], tags=["parcelas"])
def parcel_log(parcel_id: int, limit: int = Query(100, ge=1, le=500), session: Session = Depends(get_session), user=Depends(reader)):
    """Diario de la parcela: notas, riegos y avisos, lo más reciente primero."""
    if session.get(Parcel, parcel_id) is None:
        raise HTTPException(404, "Parcela no encontrada")
    require_parcel(session, user, parcel_id, demo=config.PUBLIC_READ)
    return historial.historial(session, parcel_id, limit)


@router.post("/parcels/{parcel_id}/log", response_model=LogEntry, status_code=201, tags=["parcelas"])
def add_log(parcel_id: int, body: LogIn, session: Session = Depends(get_session), user: User = Depends(current_user)):
    lock_permissions(session, user)
    parcela = session.get(Parcel, parcel_id)
    if parcela is None:
        raise HTTPException(404, "Parcela no encontrada")
    require_parcel(session, user, parcel_id, "write")
    if body.watered_area_ha and parcela.area_ha and body.watered_area_ha > parcela.area_ha:
        raise HTTPException(422, "La superficie regada supera la superficie de la parcela")
    return historial.apuntar(session, parcel_id, body, user)


@router.get("/parcels/{parcel_id}/watering-log", response_model=list[LogEntry], tags=["riego"])
def watering_log(parcel_id: int, start: datetime = Query(alias="from"), end: datetime = Query(alias="to"),
                 session: Session = Depends(get_session), user=Depends(reader)):
    require_parcel(session, user, parcel_id, demo=config.PUBLIC_READ)
    start, end = services.to_utc(start), services.to_utc(end)
    if not start < end <= start + timedelta(days=35):
        raise HTTPException(422, "Indica un periodo de hasta 35 días")
    return historial.riegos(session, parcel_id, start, end)


@router.get("/parcels/{parcel_id}/treatments", response_model=list[TreatmentOut], tags=["tratamientos"])
def list_treatments(parcel_id: int, session: Session = Depends(get_session), user: User = Depends(current_user)):
    require_parcel(session, user, parcel_id)
    return session.exec(select(ParcelTreatment).where(ParcelTreatment.parcel_id == parcel_id)
                        .order_by(ParcelTreatment.product_key)).all()


@router.get("/agenda", response_model=AgendaOut, tags=["parcelas"])
def field_agenda(parcel_id: int | None = None, session: Session = Depends(get_session), user: User = Depends(current_user)):
    visibles = visible_parcels(session, user)
    if parcel_id is not None:
        if parcel_id not in visibles:
            raise HTTPException(403, "No tienes permiso para esta parcela")
        visibles = {parcel_id}
    if not visibles:
        return {"irrigations": [], "treatments": []}
    treatments = session.exec(select(ParcelTreatment).where(col(ParcelTreatment.parcel_id).in_(visibles))).all()
    irrigations = programados.agenda(session, visibles)
    return {"irrigations": irrigations, "treatments": treatments,
            "forecast_changes": field_insights.review_forecasts(session, irrigations)}


@router.put("/parcels/{parcel_id}/treatments", response_model=TreatmentOut, tags=["tratamientos"])
def save_treatment(parcel_id: int, body: TreatmentIn, session: Session = Depends(get_session), user: User = Depends(current_user)):
    lock_permissions(session, user)
    require_parcel(session, user, parcel_id, "write")
    key = body.product.casefold()
    item = session.exec(select(ParcelTreatment).where(
        ParcelTreatment.parcel_id == parcel_id, ParcelTreatment.product_key == key,
    )).first()
    if item is None:
        item = ParcelTreatment(parcel_id=parcel_id, product_key=key, **body.model_dump())
    else:
        item.sqlmodel_update(body)
    session.add(item)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "El tratamiento acaba de cambiar. Vuelve a cargar la agenda.")
    session.refresh(item)
    return item


@router.delete("/parcels/{parcel_id}/log/{event_id}", status_code=204, tags=["parcelas"])
def delete_log(parcel_id: int, event_id: int, session: Session = Depends(get_session), user: User = Depends(current_user)):
    lock_permissions(session, user)
    require_parcel(session, user, parcel_id, "edit_parcel")
    if not historial.borrar(session, parcel_id, event_id):
        raise HTTPException(404, "Apunte no encontrado")


def _riego(fn, *a, **k):
    try:
        return fn(*a, **k)
    except programados.ErrorRiego as e:
        raise HTTPException(e.status, e.detail)


@router.get("/parcels/{parcel_id}/irrigations", response_model=list[IrrigationOut], tags=["riego"])
def list_irrigations(parcel_id: int, session: Session = Depends(get_session), user=Depends(reader)):
    """Riegos programados de la parcela: primero los pendientes, luego los últimos cerrados."""
    if session.get(Parcel, parcel_id) is None:
        raise HTTPException(404, "Parcela no encontrada")
    require_parcel(session, user, parcel_id, demo=config.PUBLIC_READ)
    return programados.listar(session, parcel_id)


@router.post("/parcels/{parcel_id}/irrigations", response_model=IrrigationOut, status_code=201, tags=["riego"])
def schedule_irrigation(parcel_id: int, body: IrrigationIn, session: Session = Depends(get_session), user: User = Depends(current_user)):
    lock_permissions(session, user)
    if session.get(Parcel, parcel_id) is None:
        raise HTTPException(404, "Parcela no encontrada")
    require_parcel(session, user, parcel_id, "write")
    return _riego(programados.programar, session, parcel_id, body, user)


@router.get("/parcels/{parcel_id}/irrigations/due", response_model=list[IrrigationOut], tags=["riego"])
def due_irrigations(parcel_id: int, session: Session = Depends(get_session), user: User = Depends(current_user)):
    """Para la válvula: los riegos que ya le tocan a esta parcela."""
    if session.get(Parcel, parcel_id) is None:
        raise HTTPException(404, "Parcela no encontrada")
    require_parcel(session, user, parcel_id)
    return programados.pendientes_ya(session, parcel_id)


@router.post("/irrigations/{irrigation_id}/done", response_model=IrrigationOut, tags=["riego"])
def irrigation_done(irrigation_id: int, body: IrrigationDone = IrrigationDone(), session: Session = Depends(get_session), user: User = Depends(current_user)):
    lock_permissions(session, user)
    irrigation = session.get(ScheduledIrrigation, irrigation_id)
    if irrigation is None:
        raise HTTPException(404, "Riego no encontrado")
    require_parcel(session, user, irrigation.parcel_id, "write")
    return _riego(programados.hecho, session, irrigation_id, body, user)


@router.patch("/irrigations/{irrigation_id}", response_model=IrrigationOut, tags=["riego"])
def reschedule_irrigation(irrigation_id: int, body: IrrigationIn, session: Session = Depends(get_session), user: User = Depends(current_user)):
    lock_permissions(session, user)
    irrigation = session.get(ScheduledIrrigation, irrigation_id)
    if irrigation is None:
        raise HTTPException(404, "Riego no encontrado")
    require_parcel(session, user, irrigation.parcel_id, "write")
    return _riego(programados.reprogramar, session, irrigation_id, body)


@router.delete("/irrigations/{irrigation_id}", status_code=204, tags=["riego"])
def cancel_irrigation(irrigation_id: int, session: Session = Depends(get_session), user: User = Depends(current_user)):
    lock_permissions(session, user)
    irrigation = session.get(ScheduledIrrigation, irrigation_id)
    if irrigation is None:
        raise HTTPException(404, "Riego no encontrado")
    require_parcel(session, user, irrigation.parcel_id, "write")
    _riego(programados.cancelar, session, irrigation_id)


@router.get("/parcels/{parcel_id}/series", response_model=SeriesOut, tags=["datos"])
def parcel_series(
    parcel_id: int,
    date_from: Optional[datetime] = Query(None, alias="from", description="ISO 8601. Por defecto, 24 h antes de 'to'"),
    date_to: Optional[datetime] = Query(None, alias="to", description="ISO 8601. Por defecto, ahora. Puede ser futuro (previsión)"),
    points: int = Query(300, ge=20, le=1000, description="Tramos aproximados: al acercar el zoom los tramos se afinan"),
    sensors: Optional[str] = Query(None, description="Ids separados por comas; por defecto, todos"),
    weather: bool = Query(True, description="Incluir el tiempo exterior (Open-Meteo)"),
    session: Session = Depends(get_session),
    user=Depends(reader),
):
    """Todos los sensores de la parcela en una sola llamada, para una gráfica con zoom."""
    parcel = session.get(Parcel, parcel_id)
    if parcel is None:
        raise HTTPException(404, "Parcela no encontrada")
    require_parcel(session, user, parcel_id, demo=config.PUBLIC_READ)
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
    user=Depends(reader),
):
    """Previsión diaria del tiempo en la posición de la parcela (Open-Meteo)."""
    parcel = session.get(Parcel, parcel_id)
    if parcel is None:
        raise HTTPException(404, "Parcela no encontrada")
    require_parcel(session, user, parcel_id, demo=config.PUBLIC_READ)
    if parcel.lat is None or parcel.lon is None:
        raise HTTPException(409, "La parcela no tiene posición en el mapa")
    dias = tiempo.semana(parcel.lat, parcel.lon, days)
    if dias is None:
        raise HTTPException(503, "No se pudo consultar el tiempo")
    return dias


@router.get("/parcels/{parcel_id}/sensors", response_model=list[SensorOut], tags=["parcelas"])
def parcel_sensors(parcel_id: int, session: Session = Depends(get_session), user=Depends(reader)):
    if session.get(Parcel, parcel_id) is None:
        raise HTTPException(404, "Parcela no encontrada")
    require_parcel(session, user, parcel_id, demo=config.PUBLIC_READ)
    return session.exec(select(Sensor).where(Sensor.parcel_id == parcel_id).order_by(Sensor.id)).all()


@router.get("/parcels/{parcel_id}/irrigation", response_model=riego.RiegoOut, tags=["riego"])
def parcel_irrigation(parcel_id: int, session: Session = Depends(get_session), user=Depends(reader)):
    parcel = session.get(Parcel, parcel_id)
    if parcel is None:
        raise HTTPException(404, "Parcela no encontrada")
    require_parcel(session, user, parcel_id, demo=config.PUBLIC_READ)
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
    _user: User = Depends(current_user),
):
    """Recibe una lectura de un sensor (dispositivo real o simulador)."""
    lock_permissions(session, _user)
    sensor = _sensor_or_404(session, sensor_id)
    allowed = (
        permissions(session, _user, sensor.parcel_id).get("write", False)
        or (_user.role == "device" and sensor.device_user_id == _user.id)
        or (_user.role == "simulator" and config.PUBLIC_READ and sensor.device_user_id is None
            and parcel_rank(session, _user, sensor.parcel_id, demo=True) > 0)
    )
    if not allowed:
        raise HTTPException(403, "Esta cuenta no puede enviar lecturas de ese sensor")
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
    user=Depends(reader),
):
    """Histórico de un sensor, de la lectura más reciente a la más antigua."""
    sensor = _sensor_or_404(session, sensor_id)
    require_parcel(session, user, sensor.parcel_id, demo=config.PUBLIC_READ)
    return services.history(session, sensor, date_from, date_to, limit)


@router.get("/sensors/{sensor_id}/stats", response_model=StatsOut, tags=["datos"])
def get_stats(
    sensor_id: str,
    interval: str = Query("hour", pattern="^(hour|day)$", description="Agrupar por hora o por día (UTC)"),
    date_from: Optional[datetime] = Query(None, alias="from", description="ISO 8601. Por defecto 48 h (hour) o 30 días (day) antes de 'to'"),
    date_to: Optional[datetime] = Query(None, alias="to", description="ISO 8601. Por defecto, ahora"),
    session: Session = Depends(get_session),
    user=Depends(reader),
):
    """Media, mínimo y máximo por hora o por día, para gráficas de más de 6 horas."""
    sensor = _sensor_or_404(session, sensor_id)
    require_parcel(session, user, sensor.parcel_id, demo=config.PUBLIC_READ)
    try:
        return services.stats(session, sensor, interval, date_from, date_to)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.get("/sensors/{sensor_id}/trend", response_model=TrendOut, tags=["datos"])
def get_trend(
    sensor_id: str,
    hours: int = Query(6, ge=1, le=72, description="Horas hacia atrás"),
    session: Session = Depends(get_session),
    user=Depends(reader),
):
    """Datos de la tarjeta de sensor: 12 puntos de las últimas horas, cuánto ha cambiado y el rango bueno."""
    sensor = _sensor_or_404(session, sensor_id)
    require_parcel(session, user, sensor.parcel_id, demo=config.PUBLIC_READ)
    return services.trend(session, sensor, hours)


# --- Resumen y alertas -----------------------------------------------------


@router.get("/dashboard", response_model=DashboardOut, tags=["resumen"])
def get_dashboard(session: Session = Depends(get_session), user=Depends(dashboard_access)):
    services.check_stale(session)
    if isinstance(user, M2MPrincipal):
        # La clave integra las parcelas del sistema de la explotación por defecto.
        return services.dashboard(session, visible_parcels(session, None, demo=True), None)
    return services.dashboard(session, visible_parcels(session, user, demo=config.PUBLIC_READ), user)


@router.get("/ml/predictions", response_model=MLPredictionsOut, tags=["machine learning"])
def get_ml_predictions(session: Session = Depends(get_session), user=Depends(reader)):
    """Predicciones demostrativas para las parcelas que el usuario puede consultar."""
    visible = visible_parcels(session, user, demo=config.PUBLIC_READ)
    try:
        return predictions_for_parcels(session, visible)
    except FileNotFoundError as error:
        raise HTTPException(503, "El modelo ML de demostración no está instalado") from error



@router.get("/map", response_model=MapOut, tags=["resumen"])
def get_map(session: Session = Depends(get_session), user=Depends(reader)):
    ranks = parcel_ranks(session, user, demo=config.PUBLIC_READ)
    editable = {pid for pid, rank in ranks.items() if rank == ROLE_RANK["admin"]}
    return mapa.mapa(session, set(ranks), user, editable=editable)


@router.get("/alerts", response_model=list[AlertOut], tags=["alertas"])
def list_alerts(
    acknowledged: Optional[bool] = None,
    parcel_id: int | None = None,
    kind: str | None = None,
    date_from: datetime | None = Query(None, alias="from"),
    date_to: datetime | None = Query(None, alias="to"),
    limit: int = Query(100, ge=1, le=1000),
    search: str | None = Query(None, alias="q", max_length=100),
    session: Session = Depends(get_session),
    user=Depends(reader),
):
    visible = visible_parcels(session, user, demo=config.PUBLIC_READ)
    q = select(Alert, Sensor).join(Sensor, Sensor.id == Alert.sensor_id).where(Sensor.parcel_id.in_(visible))
    if search and search.strip():
        term = search.strip().lower()
        titles = [and_(Alert.type == alert_type, Sensor.type == kind)
                  for (alert_type, kind), title in texto.TITLES.items() if term in title.lower()]
        if term in "sensor sin lecturas":
            titles.append(Alert.type == "OFFLINE")
        if term in "sensor sin señal":
            titles.append(Alert.type == services.STALE_TYPE)
        q = q.join(Parcel, Parcel.id == Sensor.parcel_id).where(or_(
            func.lower(Alert.message).contains(term, autoescape=True),
            func.lower(Sensor.id).contains(term, autoescape=True),
            func.lower(Parcel.name).contains(term, autoescape=True),
            *titles,
        ))
    if parcel_id is not None:
        q = q.where(Sensor.parcel_id == parcel_id)
    if kind == "OFFLINE":
        q = q.where(Alert.type.in_(("OFFLINE", services.STALE_TYPE)))
    elif kind is not None:
        q = q.where(Alert.type == kind)
    if date_from is not None:
        q = q.where(Alert.timestamp >= services.to_utc(date_from))
    if date_to is not None:
        q = q.where(Alert.timestamp <= services.to_utc(date_to))
    services.check_stale(session)
    seen = services.seen_condition(user)
    if acknowledged is not None:
        q = q.where(seen if acknowledged else ~seen)
    q = q.order_by(Alert.timestamp.desc()).limit(limit)
    return [services.alert_out(a, sensor, services.has_seen(session, user, a)) for a, sensor in session.exec(q)]



@router.post("/alerts/ack-all", tags=["alertas"])
def ack_all_alerts(parcel_id: int | None = None, session: Session = Depends(get_session), user: User = Depends(current_user)):
    lock_permissions(session, user)
    visible = visible_parcels(session, user, minimum="revisor")
    if parcel_id is not None:
        require_parcel(session, user, parcel_id, "review")
        visible = {parcel_id}
    elif not visible:
        raise HTTPException(403, "No puedes marcar avisos como vistos")
    query = select(Alert.id).join(Sensor).where(Sensor.parcel_id.in_(visible), ~services.seen_condition(user))
    ids = list(session.exec(query))
    for alert_id in ids:
        session.add(AlertSeen(alert_id=alert_id, user_id=user.id))
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(409, "Los avisos cambiaron. Actualiza e intentalo de nuevo.") from error
    return {"acknowledged": len(ids)}


@router.post("/alerts/{alert_id}/ack", response_model=AlertOut, tags=["alertas"])
def ack_alert(alert_id: int, session: Session = Depends(get_session), _user: User = Depends(current_user)):
    lock_permissions(session, _user)
    alert = session.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(404, "Alerta no encontrada")
    sensor = _sensor_or_404(session, alert.sensor_id)
    require_parcel(session, _user, sensor.parcel_id, "review")
    services.mark_seen(session, _user, alert)
    return services.alert_out(alert, sensor, True)


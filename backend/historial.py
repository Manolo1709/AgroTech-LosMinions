# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Diario de cada parcela: notas y riegos que se apuntan a mano, junto con los avisos de sus sensores."""

from datetime import datetime

from sqlmodel import Session, col, select

from backend import services, texto
from backend.models import Alert, Parcel, ParcelEvent, Sensor, User
from backend.schemas import LogEntry, LogIn

TITULOS = {"nota": "Nota", "riego": "Riego"}


def apuntar(session: Session, parcel_id: int, body: LogIn, user: User) -> LogEntry:
    parcela = session.get(Parcel, parcel_id) if body.kind == "riego" else None
    area = body.watered_area_ha if body.watered_area_ha is not None else (parcela.area_ha if parcela else None)
    e = ParcelEvent(parcel_id=parcel_id, kind=body.kind, text=body.text, mm=body.mm, author=user.username,
                    watered_area_ha=area)
    session.add(e)
    session.commit()
    session.refresh(e)
    return _entrada(e)


def _entrada(e: ParcelEvent) -> LogEntry:
    titulo = TITULOS.get(e.kind, e.kind)
    if e.kind == "riego" and e.mm is not None:
        titulo = f"Riego de {texto.fmt(e.mm)} mm"
    return LogEntry(t=services.iso(e.timestamp), kind=e.kind, title=titulo, text=e.text, mm=e.mm,
                    watered_area_ha=e.watered_area_ha, author=e.author, id=e.id)


def riegos(session: Session, parcel_id: int, desde: datetime, hasta: datetime) -> list[LogEntry]:
    filas = session.exec(select(ParcelEvent).where(
        ParcelEvent.parcel_id == parcel_id, ParcelEvent.kind == "riego",
        ParcelEvent.timestamp >= desde, ParcelEvent.timestamp < hasta,
    ).order_by(col(ParcelEvent.timestamp), col(ParcelEvent.id))).all()
    return [_entrada(e) for e in filas]


def borrar(session: Session, parcel_id: int, event_id: int) -> bool:
    e = session.get(ParcelEvent, event_id)
    if e is None or e.parcel_id != parcel_id:
        return False
    session.delete(e)
    session.commit()
    return True


def historial(session: Session, parcel_id: int, limite: int = 100) -> list[LogEntry]:
    """Lo más reciente primero: apuntes de la parcela y avisos de sus sensores."""
    eventos = session.exec(
        select(ParcelEvent).where(ParcelEvent.parcel_id == parcel_id).order_by(col(ParcelEvent.timestamp).desc(), col(ParcelEvent.id).desc()).limit(limite)
    ).all()
    sensores = {s.id: s for s in session.exec(select(Sensor).where(Sensor.parcel_id == parcel_id)).all()}
    avisos = []
    if sensores:
        avisos = session.exec(
            select(Alert).where(col(Alert.sensor_id).in_(list(sensores))).order_by(col(Alert.timestamp).desc()).limit(limite)
        ).all()
    out = [(services.to_utc(e.timestamp), e.id, _entrada(e)) for e in eventos]
    for a in avisos:
        out.append(
            (services.to_utc(a.timestamp), a.id,
             LogEntry(t=services.iso(a.timestamp), kind="alerta", title=texto.alert_title(a.type, sensores[a.sensor_id].type), text=a.message))
        )
    out.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [entry for _, _, entry in out[:limite]]

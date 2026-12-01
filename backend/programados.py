# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Riegos programados.

Tilth guarda cuándo y cuánto regar; no abre válvulas. Un dispositivo con usuario técnico (la válvula
o su controlador) pregunta por los riegos que ya tocan (GET .../irrigations/due), riega y avisa
(POST /api/irrigations/{id}/done). Al avisar se apunta el riego en el diario de la parcela.
"""

from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import update
from sqlmodel import Session, col, select

from backend import services
from backend.models import Parcel, ParcelEvent, ScheduledIrrigation, User
from backend.schemas import IrrigationDone, IrrigationIn, IrrigationOut

MAX_ADELANTO_DIAS = 60


class ErrorRiego(Exception):
    def __init__(self, status: int, detail: str):
        self.status, self.detail = status, detail


def _out(r: ScheduledIrrigation, parcela: Optional[Parcel], ahora: datetime) -> IrrigationOut:
    inicio = services.to_utc(r.start)
    mm = r.done_mm if r.status == "hecho" and r.done_mm is not None else r.mm
    return IrrigationOut(
        id=r.id, parcel_id=r.parcel_id, start=services.iso(r.start), mm=r.mm, note=r.note, status=r.status,
        due=r.status == "pendiente" and inicio <= ahora, created_by=r.created_by,
        done_at=services.iso(r.done_at) if r.done_at else None, done_mm=r.done_mm,
        liters=round(mm * (parcela.area_ha or 0) * 10_000, -1) if parcela and parcela.area_ha else 0.0,
    )


def programar(session: Session, parcel_id: int, body: IrrigationIn, user: User, ahora: Optional[datetime] = None) -> IrrigationOut:
    ahora = ahora or datetime.now(timezone.utc)
    parcela = session.get(Parcel, parcel_id)
    if parcela is None:
        raise ErrorRiego(404, "Parcela no encontrada")
    inicio = services.to_utc(body.start)
    if inicio < ahora - timedelta(minutes=5):
        raise ErrorRiego(422, "La hora del riego ya ha pasado")
    if inicio > ahora + timedelta(days=MAX_ADELANTO_DIAS):
        raise ErrorRiego(422, f"No se puede programar con más de {MAX_ADELANTO_DIAS} días de adelanto")
    r = ScheduledIrrigation(parcel_id=parcel_id, start=inicio, mm=body.mm, note=body.note.strip(), created_by=user.username)
    session.add(r)
    session.commit()
    session.refresh(r)
    return _out(r, parcela, ahora)


def listar(session: Session, parcel_id: int, estado: Optional[str] = None, ahora: Optional[datetime] = None) -> list[IrrigationOut]:
    ahora = ahora or datetime.now(timezone.utc)
    parcela = session.get(Parcel, parcel_id)
    q = select(ScheduledIrrigation).where(ScheduledIrrigation.parcel_id == parcel_id)
    if estado:
        q = q.where(ScheduledIrrigation.status == estado)
    # Los pendientes primero por hora; luego lo ya cerrado, lo más reciente antes.
    filas = session.exec(q.order_by(col(ScheduledIrrigation.start))).all()
    pendientes = [r for r in filas if r.status == "pendiente"]
    cerrados = sorted((r for r in filas if r.status != "pendiente"), key=lambda r: services.to_utc(r.start), reverse=True)
    return [_out(r, parcela, ahora) for r in pendientes + cerrados[:30]]


def pendientes_ya(session: Session, parcel_id: int, ahora: Optional[datetime] = None) -> list[IrrigationOut]:
    """Lo que la válvula tiene que regar ya: pendientes cuya hora ha llegado."""
    return [r for r in listar(session, parcel_id, "pendiente", ahora) if r.due]


def _de_la_parcela(session: Session, riego_id: int) -> ScheduledIrrigation:
    r = session.get(ScheduledIrrigation, riego_id)
    if r is None:
        raise ErrorRiego(404, "Riego no encontrado")
    return r


def cancelar(session: Session, riego_id: int) -> None:
    r = _de_la_parcela(session, riego_id)
    result = session.exec(update(ScheduledIrrigation).where(
        ScheduledIrrigation.id == r.id, ScheduledIrrigation.status == "pendiente",
    ).values(status="cancelado"))
    if not result.rowcount:
        raise ErrorRiego(409, "Solo se puede cancelar un riego pendiente")
    session.commit()


def hecho(session: Session, riego_id: int, body: IrrigationDone, user: User, ahora: Optional[datetime] = None) -> IrrigationOut:
    """El dispositivo avisa de que ha regado: se cierra y queda apuntado en el diario."""
    ahora = ahora or datetime.now(timezone.utc)
    r = _de_la_parcela(session, riego_id)
    applied = body.mm if body.mm is not None else r.mm
    result = session.exec(update(ScheduledIrrigation).where(
        ScheduledIrrigation.id == r.id, ScheduledIrrigation.status == "pendiente",
    ).values(status="hecho", done_at=ahora, done_mm=applied))
    if not result.rowcount:
        raise ErrorRiego(409, "Ese riego ya estaba cerrado")
    session.add(
        ParcelEvent(
            parcel_id=r.parcel_id, kind="riego", mm=applied, author=user.username,
            text="Riego programado" + (f": {r.note}" if r.note else ""), timestamp=ahora,
        )
    )
    session.commit()
    session.refresh(r)
    return _out(r, session.get(Parcel, r.parcel_id), ahora)

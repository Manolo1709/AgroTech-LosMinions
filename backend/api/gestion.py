# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Gestión de parcelas y sensores. Las acciones validan los permisos en el servidor."""

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from backend import mantenimiento as m
from backend.access import require_parcel
from backend.api.deps import admin_only, current_user
from backend.db import get_session
from backend.mantenimiento import ErrorGestion
from backend.models import User
from backend.schemas import ParcelIn, ParcelOut, ParcelUpdate, SensorIn, SensorOut, SensorUpdate

router = APIRouter(prefix="/api", tags=["gestión"])


def _http(e: ErrorGestion) -> HTTPException:
    return HTTPException(e.status, e.mensaje)


@router.post("/parcels", response_model=ParcelOut, status_code=201)
def create_parcel(body: ParcelIn, session: Session = Depends(get_session), user: User = Depends(current_user)):
    if user.role in ("device", "simulator"):
        raise HTTPException(403, "Esta cuenta no puede crear parcelas")
    try:
        return m.create_parcel(session, body, owner_id=user.id if user.role != "admin" else None)
    except ErrorGestion as e:
        raise _http(e)


@router.patch("/parcels/{parcel_id}", response_model=ParcelOut)
def update_parcel(parcel_id: int, body: ParcelUpdate, session: Session = Depends(get_session),
                  user: User = Depends(current_user)):
    require_parcel(session, user, parcel_id, "edit_parcel")
    try:
        return m.update_parcel(session, parcel_id, body)
    except ErrorGestion as e:
        raise _http(e)


@router.delete("/parcels/{parcel_id}", status_code=204)
def delete_parcel(parcel_id: int, session: Session = Depends(get_session), _=Depends(admin_only)):
    """Solo se puede borrar una parcela sin sensores (borra antes sus sensores)."""
    try:
        m.delete_parcel(session, parcel_id)
    except ErrorGestion as e:
        raise _http(e)


@router.post("/sensors", response_model=SensorOut, status_code=201)
def create_sensor(body: SensorIn, session: Session = Depends(get_session), _=Depends(admin_only)):
    try:
        return m.create_sensor(session, body)
    except ErrorGestion as e:
        raise _http(e)


@router.patch("/sensors/{sensor_id}", response_model=SensorOut)
def update_sensor(sensor_id: str, body: SensorUpdate, session: Session = Depends(get_session), _=Depends(admin_only)):
    """Cambia datos o umbrales. `null` quita un umbral."""
    try:
        return m.update_sensor(session, sensor_id, body)
    except ErrorGestion as e:
        raise _http(e)


@router.delete("/sensors/{sensor_id}", status_code=204)
def delete_sensor(sensor_id: str, session: Session = Depends(get_session), _=Depends(admin_only)):
    """Borra el sensor con todas sus lecturas y avisos."""
    try:
        m.delete_sensor(session, sensor_id)
    except ErrorGestion as e:
        raise _http(e)

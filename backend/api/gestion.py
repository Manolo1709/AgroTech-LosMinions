# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Gestión de parcelas y sensores. Las acciones validan los permisos en el servidor."""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlmodel import Session

from backend import config, fotos, organization as org
from backend import mantenimiento as m
from backend.access import require_parcel
from backend.api.deps import current_user
from backend.db import get_session
from backend.mantenimiento import ErrorGestion
from backend.models import ParcelImage, User
from backend.schemas import ParcelIn, ParcelOut, ParcelUpdate, SensorIn, SensorOut, SensorUpdate

router = APIRouter(prefix="/api", tags=["gestión"])


def _http(e: ErrorGestion) -> HTTPException:
    return HTTPException(e.status, e.mensaje)


@router.post("/parcels", response_model=ParcelOut, status_code=201)
def create_parcel(body: ParcelIn, session: Session = Depends(get_session), user: User = Depends(current_user)):
    org.lock_permissions(session, user)
    holding_id = org.parcel_holding(session, user, body.holding_id)
    try:
        return m.create_parcel(session, body.model_copy(update={"holding_id": holding_id}))
    except ErrorGestion as e:
        raise _http(e)


@router.patch("/parcels/{parcel_id}", response_model=ParcelOut)
def update_parcel(parcel_id: int, body: ParcelUpdate, session: Session = Depends(get_session),
                  user: User = Depends(current_user)):
    org.lock_permissions(session, user)
    require_parcel(session, user, parcel_id, "edit_parcel")
    try:
        return m.update_parcel(session, parcel_id, body)
    except ErrorGestion as e:
        raise _http(e)


@router.delete("/parcels/{parcel_id}", status_code=204)
def delete_parcel(parcel_id: int, session: Session = Depends(get_session), user: User = Depends(current_user)):
    """Solo se puede borrar una parcela sin sensores (borra antes sus sensores)."""
    org.lock_permissions(session, user)
    org.require_parcel_owner(session, user, parcel_id)
    try:
        m.delete_parcel(session, parcel_id)
    except ErrorGestion as e:
        raise _http(e)


@router.post("/parcels/{parcel_id}/photo", status_code=201)
async def upload_photo(parcel_id: int, request: Request, session: Session = Depends(get_session), user: User = Depends(current_user)):
    """Sube la foto: el cuerpo de la petición es la imagen (JPEG, PNG o WebP, hasta 5 MB)."""
    require_parcel(session, user, parcel_id, "edit_parcel")
    cuerpo = bytearray()
    async for trozo in request.stream():
        cuerpo += trozo
        if len(cuerpo) > config.FOTO_MAX_BYTES:
            raise HTTPException(413, "La foto pesa demasiado (máximo 5 MB)")
    org.lock_permissions(session, user)
    require_parcel(session, user, parcel_id, "edit_parcel")
    try:
        ext = fotos.guardar(parcel_id, bytes(cuerpo))
    except fotos.ErrorFoto as e:
        raise HTTPException(e.status, e.detail)
    picture = session.get(ParcelImage, parcel_id)
    if picture is not None:
        session.delete(picture)
        session.commit()
    return {"parcel_id": parcel_id, "tipo": ext}


@router.delete("/parcels/{parcel_id}/photo", status_code=204)
def delete_photo(parcel_id: int, session: Session = Depends(get_session), user: User = Depends(current_user)):
    org.lock_permissions(session, user)
    require_parcel(session, user, parcel_id, "edit_parcel")
    fotos.borrar(parcel_id)
    picture = session.get(ParcelImage, parcel_id)
    if picture is not None:
        session.delete(picture)
        session.commit()


@router.post("/sensors", response_model=SensorOut, status_code=201)
def create_sensor(body: SensorIn, session: Session = Depends(get_session), user: User = Depends(current_user)):
    org.lock_permissions(session, user)
    require_parcel(session, user, body.parcel_id, "link_sensors")
    try:
        return m.create_sensor(session, body)
    except ErrorGestion as e:
        raise _http(e)


@router.patch("/sensors/{sensor_id}", response_model=SensorOut)
def update_sensor(sensor_id: str, body: SensorUpdate, session: Session = Depends(get_session), user: User = Depends(current_user)):
    """Cambia datos o umbrales. `null` quita un umbral."""
    org.lock_permissions(session, user)
    try:
        require_parcel(session, user, m.sensor_or_404(session, sensor_id).parcel_id, "link_sensors")
        if body.parcel_id is not None:
            require_parcel(session, user, body.parcel_id, "link_sensors")
        return m.update_sensor(session, sensor_id, body)
    except ErrorGestion as e:
        raise _http(e)


@router.delete("/sensors/{sensor_id}", status_code=204)
def delete_sensor(sensor_id: str, session: Session = Depends(get_session), user: User = Depends(current_user)):
    """Borra el sensor con todas sus lecturas y avisos."""
    org.lock_permissions(session, user)
    try:
        require_parcel(session, user, m.sensor_or_404(session, sensor_id).parcel_id, "link_sensors")
        m.delete_sensor(session, sensor_id)
    except ErrorGestion as e:
        raise _http(e)

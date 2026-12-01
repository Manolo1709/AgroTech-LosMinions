# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Gestión de parcelas y sensores. Las acciones validan los permisos en el servidor."""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlmodel import Session

from backend import config, fotos
from backend import mantenimiento as m
from backend.access import require_parcel
from backend.api.deps import admin_only, current_user
from backend.db import get_session
from backend.mantenimiento import ErrorGestion
from backend.models import ParcelImage, User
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


def _existe(session: Session, parcel_id: int) -> None:
    try:
        m.parcel_or_404(session, parcel_id)
    except ErrorGestion as e:
        raise _http(e)


@router.post("/parcels/{parcel_id}/photo", status_code=201)
async def upload_photo(parcel_id: int, request: Request, session: Session = Depends(get_session), _=Depends(admin_only)):
    """Sube la foto: el cuerpo de la petición es la imagen (JPEG, PNG o WebP, hasta 5 MB)."""
    _existe(session, parcel_id)
    cuerpo = bytearray()
    async for trozo in request.stream():
        cuerpo += trozo
        if len(cuerpo) > config.FOTO_MAX_BYTES:
            raise HTTPException(413, "La foto pesa demasiado (máximo 5 MB)")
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
def delete_photo(parcel_id: int, session: Session = Depends(get_session), _=Depends(admin_only)):
    _existe(session, parcel_id)
    fotos.borrar(parcel_id)
    picture = session.get(ParcelImage, parcel_id)
    if picture is not None:
        session.delete(picture)
        session.commit()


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

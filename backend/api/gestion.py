# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Gestión de parcelas y sensores por API (solo rol admin). La lógica está en backend/mantenimiento.py."""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlmodel import Session

from backend import config, fotos
from backend import mantenimiento as m
from backend.api.deps import admin_only
from backend.db import get_session
from backend.mantenimiento import ErrorGestion
from backend.schemas import ParcelIn, ParcelOut, ParcelUpdate, SensorIn, SensorOut, SensorUpdate

router = APIRouter(prefix="/api", tags=["gestión (admin)"], dependencies=[Depends(admin_only)])


def _http(e: ErrorGestion) -> HTTPException:
    return HTTPException(e.status, e.mensaje)


def _existe(session: Session, parcel_id: int) -> None:
    try:
        m.parcel_or_404(session, parcel_id)
    except ErrorGestion as e:
        raise _http(e)


@router.post("/parcels", response_model=ParcelOut, status_code=201)
def create_parcel(body: ParcelIn, session: Session = Depends(get_session)):
    try:
        return m.create_parcel(session, body)
    except ErrorGestion as e:
        raise _http(e)


@router.patch("/parcels/{parcel_id}", response_model=ParcelOut)
def update_parcel(parcel_id: int, body: ParcelUpdate, session: Session = Depends(get_session)):
    try:
        return m.update_parcel(session, parcel_id, body)
    except ErrorGestion as e:
        raise _http(e)


@router.delete("/parcels/{parcel_id}", status_code=204)
def delete_parcel(parcel_id: int, session: Session = Depends(get_session)):
    """Solo se puede borrar una parcela sin sensores (borra antes sus sensores)."""
    try:
        m.delete_parcel(session, parcel_id)
    except ErrorGestion as e:
        raise _http(e)


@router.post("/parcels/{parcel_id}/photo", status_code=201)
async def upload_photo(parcel_id: int, request: Request, session: Session = Depends(get_session)):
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
    return {"parcel_id": parcel_id, "tipo": ext}


@router.delete("/parcels/{parcel_id}/photo", status_code=204)
def delete_photo(parcel_id: int, session: Session = Depends(get_session)):
    _existe(session, parcel_id)
    fotos.borrar(parcel_id)


@router.post("/sensors", response_model=SensorOut, status_code=201)
def create_sensor(body: SensorIn, session: Session = Depends(get_session)):
    try:
        return m.create_sensor(session, body)
    except ErrorGestion as e:
        raise _http(e)


@router.patch("/sensors/{sensor_id}", response_model=SensorOut)
def update_sensor(sensor_id: str, body: SensorUpdate, session: Session = Depends(get_session)):
    """Cambia datos o umbrales. `null` quita un umbral."""
    try:
        return m.update_sensor(session, sensor_id, body)
    except ErrorGestion as e:
        raise _http(e)


@router.delete("/sensors/{sensor_id}", status_code=204)
def delete_sensor(sensor_id: str, session: Session = Depends(get_session)):
    """Borra el sensor con todas sus lecturas y avisos."""
    try:
        m.delete_sensor(session, sensor_id)
    except ErrorGestion as e:
        raise _http(e)

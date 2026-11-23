# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Gestión de parcelas y sensores (solo rol admin)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, delete, func, select

from backend.api.deps import admin_only
from backend.db import get_session
from backend.models import Alert, Parcel, Sensor, SensorData
from backend.schemas import ParcelIn, ParcelOut, ParcelUpdate, SensorIn, SensorOut, SensorUpdate

router = APIRouter(prefix="/api", tags=["gestión (admin)"], dependencies=[Depends(admin_only)])


def _parcel_out(session: Session, p: Parcel) -> ParcelOut:
    n = session.exec(select(func.count(Sensor.id)).where(Sensor.parcel_id == p.id)).one()
    return ParcelOut(id=p.id, name=p.name, location=p.location, area_ha=p.area_ha, sensor_count=n)


def _parcel_or_404(session: Session, parcel_id: int) -> Parcel:
    p = session.get(Parcel, parcel_id)
    if p is None:
        raise HTTPException(404, "Parcela no encontrada")
    return p


def _sensor_or_404(session: Session, sensor_id: str) -> Sensor:
    s = session.get(Sensor, sensor_id)
    if s is None:
        raise HTTPException(404, "Sensor no encontrado")
    return s


def _check_name_free(session: Session, name: str, except_id: int | None = None) -> None:
    other = session.exec(select(Parcel).where(func.lower(Parcel.name) == name.strip().lower())).first()
    if other is not None and other.id != except_id:
        raise HTTPException(409, "Ya existe una parcela con ese nombre")


# --- Parcelas ---------------------------------------------------------------


@router.post("/parcels", response_model=ParcelOut, status_code=201)
def create_parcel(body: ParcelIn, session: Session = Depends(get_session)):
    _check_name_free(session, body.name)
    p = Parcel(name=body.name.strip(), location=body.location.strip(), area_ha=body.area_ha)
    session.add(p)
    session.commit()
    session.refresh(p)
    return _parcel_out(session, p)


@router.patch("/parcels/{parcel_id}", response_model=ParcelOut)
def update_parcel(parcel_id: int, body: ParcelUpdate, session: Session = Depends(get_session)):
    p = _parcel_or_404(session, parcel_id)
    cambios = body.model_dump(exclude_unset=True)
    if cambios.get("name") is None:
        cambios.pop("name", None)
    if "name" in cambios:
        _check_name_free(session, cambios["name"], except_id=p.id)
        cambios["name"] = cambios["name"].strip()
    if cambios.get("location") is None:
        cambios.pop("location", None)
    for k, v in cambios.items():
        setattr(p, k, v)
    session.add(p)
    session.commit()
    session.refresh(p)
    return _parcel_out(session, p)


@router.delete("/parcels/{parcel_id}", status_code=204)
def delete_parcel(parcel_id: int, session: Session = Depends(get_session)):
    """Solo se puede borrar una parcela sin sensores (borra antes sus sensores)."""
    p = _parcel_or_404(session, parcel_id)
    if session.exec(select(func.count(Sensor.id)).where(Sensor.parcel_id == p.id)).one():
        raise HTTPException(409, "La parcela tiene sensores: bórralos antes")
    session.delete(p)
    session.commit()


# --- Sensores y umbrales -----------------------------------------------------


@router.post("/sensors", response_model=SensorOut, status_code=201)
def create_sensor(body: SensorIn, session: Session = Depends(get_session)):
    _parcel_or_404(session, body.parcel_id)
    if session.get(Sensor, body.id) is not None:
        raise HTTPException(409, "Ya existe un sensor con ese id")
    s = Sensor(**body.model_dump())
    session.add(s)
    session.commit()
    session.refresh(s)
    return s


@router.patch("/sensors/{sensor_id}", response_model=SensorOut)
def update_sensor(sensor_id: str, body: SensorUpdate, session: Session = Depends(get_session)):
    """Cambia datos o umbrales. Los umbrales y el rango se validan con los valores finales."""
    s = _sensor_or_404(session, sensor_id)
    cambios = body.model_dump(exclude_unset=True)
    # Los campos de texto y la parcela no admiten null; los umbrales sí (quitarlos).
    for campo in ("parcel_id", "type", "unit", "description"):
        if campo in cambios and cambios[campo] is None:
            del cambios[campo]
    if "parcel_id" in cambios:
        _parcel_or_404(session, cambios["parcel_id"])
    final = {k: cambios.get(k, getattr(s, k)) for k in ("threshold_low", "threshold_high", "range_low", "range_high")}
    for lo, hi, nombre in (("threshold_low", "threshold_high", "umbrales"), ("range_low", "range_high", "rango bueno")):
        if final[lo] is not None and final[hi] is not None and final[lo] >= final[hi]:
            raise HTTPException(422, f"{nombre}: el mínimo debe ser menor que el máximo")
    for k, v in cambios.items():
        setattr(s, k, v)
    session.add(s)
    session.commit()
    session.refresh(s)
    return s


@router.delete("/sensors/{sensor_id}", status_code=204)
def delete_sensor(sensor_id: str, session: Session = Depends(get_session)):
    """Borra el sensor con todas sus lecturas y avisos."""
    s = _sensor_or_404(session, sensor_id)
    session.exec(delete(SensorData).where(SensorData.sensor_id == s.id))
    session.exec(delete(Alert).where(Alert.sensor_id == s.id))
    session.delete(s)
    session.commit()

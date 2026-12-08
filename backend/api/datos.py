# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Parcelas de ejemplo con datos reales (solo admin): ver, crear y borrar."""

from fastapi import APIRouter, Depends
from sqlmodel import Session

from backend import datos_reales
from backend.api.deps import admin_only
from backend.db import get_session

router = APIRouter(prefix="/api/datos-reales", tags=["datos reales (admin)"], dependencies=[Depends(admin_only)])


@router.get("")
def ver(session: Session = Depends(get_session)):
    return {**datos_reales.estado(session), "identidad_verificada": True}


@router.post("", status_code=201)
def crear(session: Session = Depends(get_session)):
    """Crea las parcelas y trae ya las últimas 48 h. Si Open-Meteo no responde, se rellenan en la siguiente hora."""
    datos_reales.crear(session)
    añadidas = datos_reales.actualizar(session)
    return {**datos_reales.estado(session), "añadidas": añadidas}


@router.delete("")
def borrar(session: Session = Depends(get_session)):
    return {"borradas": datos_reales.borrar(session)}

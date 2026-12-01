# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Copias de seguridad por API (solo admin)."""

import asyncio

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from backend import copias
from backend.api.deps import admin_only

router = APIRouter(prefix="/api/backups", tags=["copias (admin)"], dependencies=[Depends(admin_only)])


class CopiaOut(BaseModel):
    name: str
    size: int
    created: str


@router.get("", response_model=list[CopiaOut])
def list_backups():
    return copias.listar()


@router.post("", response_model=CopiaOut, status_code=201)
async def create_backup():
    try:
        ruta = await asyncio.to_thread(copias.crear)
    except copias.ErrorCopia as e:
        raise HTTPException(501, str(e))
    return next(c for c in copias.listar() if c["name"] == ruta.name)


@router.get("/{name}")
def download_backup(name: str):
    ruta = copias.ruta_de(name)
    if ruta is None:
        raise HTTPException(404, "Copia no encontrada")
    return FileResponse(ruta, media_type="application/gzip", filename=name)

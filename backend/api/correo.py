# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Avisos por correo: cada usuario decide si los quiere y a qué dirección."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session

from backend import notificar
from backend.api.deps import current_user
from backend.db import get_session
from backend.models import User

router = APIRouter(prefix="/api/me/correo", tags=["correo"])


class CorreoOut(BaseModel):
    email: str
    avisos_email: bool
    servidor_configurado: bool  # False si el administrador aún no ha puesto el servidor de correo


class CorreoIn(BaseModel):
    email: str = ""
    avisos_email: bool = False


def _out(u: User) -> CorreoOut:
    return CorreoOut(email=u.email, avisos_email=u.avisos_email, servidor_configurado=notificar.correo_activo())


@router.get("", response_model=CorreoOut)
def ver(user: User = Depends(current_user)):
    return _out(user)


@router.put("", response_model=CorreoOut)
def guardar(body: CorreoIn, session: Session = Depends(get_session), user: User = Depends(current_user)):
    email = body.email.strip()
    if email and not notificar.email_valido(email):
        raise HTTPException(422, "Ese correo no parece válido")
    if body.avisos_email and not email:
        raise HTTPException(422, "Escribe un correo para recibir los avisos")
    user.email = email
    user.avisos_email = body.avisos_email and bool(email)
    session.add(user)
    session.commit()
    session.refresh(user)
    return _out(user)


@router.post("/prueba")
def prueba(user: User = Depends(current_user)):
    """Manda un correo de prueba a la dirección guardada, para comprobar que llega."""
    if not notificar.correo_activo():
        raise HTTPException(409, "El servidor de correo aún no está configurado: díselo al administrador")
    if not user.email:
        raise HTTPException(422, "Guarda primero tu correo")
    try:
        notificar.enviar_correo([user.email], "Tilth: correo de prueba", "Si lees esto, los avisos de Tilth te llegarán a esta dirección.")
    except Exception as e:
        raise HTTPException(502, f"No se pudo enviar: {type(e).__name__}")
    return {"enviado": True}

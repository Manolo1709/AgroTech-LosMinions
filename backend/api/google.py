# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Entrar con Google. Solo pueden entrar usuarios que el administrador ha dado de alta con su cuenta de Google."""

from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlmodel import Session, func, select

from backend import config, limite
from backend.db import get_session
from backend.models import User
from backend.schemas import TokenOut
from backend.security import create_token

router = APIRouter(prefix="/api/auth/google", tags=["auth"])

TOKENINFO = "https://oauth2.googleapis.com/tokeninfo"
EMISORES = ("accounts.google.com", "https://accounts.google.com")


def verificar(credencial: str) -> dict:
    """Pregunta a Google si la credencial es suya y vale; devuelve sus datos o lanza ValueError."""
    r = httpx.get(TOKENINFO, params={"id_token": credencial}, timeout=10)
    if r.status_code != 200:
        raise ValueError("Google no reconoce esta credencial")
    datos = r.json()
    if datos.get("aud") != config.GOOGLE_CLIENT_ID or datos.get("iss") not in EMISORES:
        raise ValueError("La credencial no es para Tilth")
    if str(datos.get("email_verified")).lower() != "true" or not datos.get("email"):
        raise ValueError("Google no ha verificado este correo")
    return datos


class ConfigOut(BaseModel):
    client_id: str


class GoogleIn(BaseModel):
    credential: str


@router.get("/config", response_model=ConfigOut)
def configuracion():
    return ConfigOut(client_id=config.GOOGLE_CLIENT_ID)


def buscar_usuario(session: Session, email: str) -> Optional[User]:
    return session.exec(select(User).where(func.lower(User.email_google) == email.strip().lower())).first()


@router.post("", response_model=TokenOut)
def entrar(body: GoogleIn, request: Request, session: Session = Depends(get_session)):
    if not config.GOOGLE_CLIENT_ID:
        raise HTTPException(404, "Entrar con Google no está activado")
    ip = limite.ip_real(request.client.host if request.client else "", request.headers)
    if segundos := limite.espera(ip):
        raise HTTPException(429, limite.mensaje_espera(segundos), {"Retry-After": str(segundos)})
    try:
        datos = verificar(body.credential)
    except Exception:
        limite.anotar_fallo(ip)
        raise HTTPException(401, "No se pudo comprobar la cuenta de Google")
    user = buscar_usuario(session, datos["email"]) if datos.get("email") else None
    if user is None:
        limite.anotar_fallo(ip)
        raise HTTPException(403, "Esta cuenta de Google no tiene usuario en Tilth. Pídele al administrador que la añada.")
    limite.anotar_acierto(ip)
    if not user.email:  # primer acceso: sus avisos irán a esta cuenta, y a los administradores les interesan
        user.email = datos["email"].strip().lower()
        user.avisos_email = user.role == "admin"
        session.add(user)
        session.commit()
    return TokenOut(access_token=create_token(user.username, user.role), role=user.role)

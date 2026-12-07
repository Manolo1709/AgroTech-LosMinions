# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Entrar con Google. Solo pueden entrar usuarios que el administrador ha dado de alta con su cuenta de Google."""

import re
import secrets
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, func, select

from backend import config, limite, organization as org
from backend.db import get_session
from backend.models import User, utcnow
from backend.schemas import TokenOut
from backend.security import create_token, hash_password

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
    registro: bool = False  # True si se puede crear una cuenta nueva con Google


class RegistroOut(TokenOut):
    nuevo: bool = False  # True si la cuenta se acaba de crear


class GoogleIn(BaseModel):
    credential: str


@router.get("/config", response_model=ConfigOut)
def configuracion():
    return ConfigOut(client_id=config.GOOGLE_CLIENT_ID, registro=bool(config.GOOGLE_CLIENT_ID) and config.GOOGLE_REGISTRO)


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
    org.lock_permissions(session)
    user = buscar_usuario(session, datos["email"]) if datos.get("email") else None
    if user is None:
        limite.anotar_fallo(ip)
        raise HTTPException(403, "Esta cuenta de Google no tiene usuario en Tilth. Pídele al administrador que la añada.")
    limite.anotar_acierto(ip)
    if not user.email:  # primer acceso: sus avisos irán a esta cuenta, y a los administradores les interesan
        user.email = datos["email"].strip().lower()
        user.avisos_email = user.role == "admin"
        if user.avisos_email:
            user.email_enabled_at = utcnow()
    org.redeem_invites(session, user)
    session.commit()
    return TokenOut(access_token=create_token(user), role=user.role)


def _nombre_libre(session: Session, email: str) -> str:
    """Usuario a partir de lo que va antes de la @, sin repetir ninguno que ya exista."""
    base = re.sub(r"[^a-z0-9._-]", "", email.split("@")[0].lower())[:24]
    base = base if len(base) >= 3 else (base + "usuario")[:12]
    nombre, n = base, 1
    while session.exec(select(User).where(User.username == nombre)).first() is not None:
        n += 1
        nombre = f"{base}{n}"
    return nombre


@router.post("/registro", response_model=RegistroOut)
def registro(body: GoogleIn, request: Request, session: Session = Depends(get_session)):
    """Entra con Google; si la cuenta no existe, crea un usuario y aplica sus invitaciones pendientes."""
    if not config.GOOGLE_CLIENT_ID or not config.GOOGLE_REGISTRO:
        raise HTTPException(404, "Registrarse con Google no está activado")
    ip = limite.ip_real(request.client.host if request.client else "", request.headers)
    if segundos := limite.espera(ip):
        raise HTTPException(429, limite.mensaje_espera(segundos), {"Retry-After": str(segundos)})
    try:
        datos = verificar(body.credential)
    except Exception:
        limite.anotar_fallo(ip)
        raise HTTPException(401, "No se pudo comprobar la cuenta de Google")
    email = datos["email"].strip().lower()
    org.lock_permissions(session)
    user = buscar_usuario(session, email)
    nuevo = user is None
    if nuevo:
        if session.exec(select(func.count(User.id))).one() >= config.GOOGLE_REGISTRO_MAX:
            raise HTTPException(403, "Ya no se admiten más usuarios nuevos. Pídele al administrador que te dé de alta.")
        user = User(
            username=_nombre_libre(session, email), password_hash=hash_password(secrets.token_urlsafe(32)),
            role="agricultor", email=email, email_google=email,
        )
        session.add(user)
    try:
        session.flush()
        org.redeem_invites(session, user)
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(409, "No se pudo crear la cuenta, inténtalo de nuevo") from error
    limite.anotar_acierto(ip)
    return RegistroOut(access_token=create_token(user), role=user.role, nuevo=nuevo)

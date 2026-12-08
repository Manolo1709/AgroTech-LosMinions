# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Crear cuenta con nombre, correo y contraseña. La cuenta nueva es de agricultor: no ve ninguna parcela
hasta que alguien se la comparte, pero puede crear su propia explotación."""

import re
import unicodedata
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, func, select

from backend import config, limite, organization as org
from backend.authentication import new_password_problem
from backend.db import get_session
from backend.models import User
from backend.notificar import email_valido
from backend.schemas import TokenOut
from backend.security import create_token, hash_password

router = APIRouter(prefix="/api/auth", tags=["auth"])

REGISTROS_POR_VENTANA = 5  # cuentas nuevas por IP en cada ventana de 15 minutos


class RegistroIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    email: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]
    password: str = Field(max_length=72)


class CuentaNuevaOut(TokenOut):
    username: str


def nombre_de_usuario(session: Session, nombre: str) -> str:
    """Usuario a partir del nombre (sin tildes ni espacios), sin repetir ninguno que ya exista."""
    texto = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9_.-]+", ".", texto).strip("._-")[:24]
    base = base if len(base) >= 3 else (base + "usuario")[:12]
    usuario, n = base, 1
    while session.exec(select(User.id).where(func.lower(User.username) == usuario)).first() is not None:
        n += 1
        usuario = f"{base}{n}"
    return usuario


@router.post("/register", response_model=CuentaNuevaOut, status_code=201)
def registrar(body: RegistroIn, request: Request, session: Session = Depends(get_session)):
    if not config.REGISTRO:
        raise HTTPException(404, "El registro no está abierto. Pide tu usuario a quien administra tu finca.")
    ip = limite.ip_real(request.client.host if request.client else "", request.headers)
    clave = f"registro:{ip}"
    if segundos := limite.espera(clave, REGISTROS_POR_VENTANA):
        raise HTTPException(429, limite.mensaje_espera(segundos), {"Retry-After": str(segundos)})
    email = body.email.lower()
    if not email_valido(email):
        raise HTTPException(422, "Revisa el correo electrónico")
    if problema := new_password_problem(body.password):
        raise HTTPException(422, problema)
    limite.anotar_fallo(clave)  # cada intento válido cuenta contra el límite de cuentas por IP

    org.lock_permissions(session)
    if session.exec(select(func.count(User.id))).one() >= config.REGISTRO_MAX:
        raise HTTPException(403, "Ya no se admiten más usuarios nuevos. Pídele al administrador que te dé de alta.")
    repetido = select(User.id).where((func.lower(User.email) == email) | (func.lower(User.email_google) == email))
    if session.exec(repetido).first() is not None:
        raise HTTPException(409, "Ya hay una cuenta con ese correo. Entra con tu usuario o con Google.")
    # El correo no está verificado: sirve para los avisos, pero no para recibir invitaciones (eso exige Google).
    user = User(username=nombre_de_usuario(session, body.name), password_hash=hash_password(body.password),
                role="agricultor", email=email)
    session.add(user)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(409, "No se pudo crear la cuenta, inténtalo de nuevo") from error
    session.refresh(user)
    return CuentaNuevaOut(access_token=create_token(user), role=user.role, username=user.username)

# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Dependencias comunes: sesión de BD y usuario autenticado."""

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import Session, select

from backend import config
from backend.db import get_session
from backend.models import User
from backend.security import decode_token

bearer = HTTPBearer(auto_error=False)


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: Session = Depends(get_session),
) -> User:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Falta el token", {"WWW-Authenticate": "Bearer"})
    payload = decode_token(creds.credentials)
    if not payload:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token no válido o caducado", {"WWW-Authenticate": "Bearer"})
    user = session.exec(select(User).where(User.username == payload["sub"])).first()
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuario no encontrado")
    return user


def reader(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: Session = Depends(get_session),
) -> User | None:
    """Para rutas GET: abiertas si AGRO_PUBLIC_READ=1, si no exigen token."""
    if config.PUBLIC_READ and creds is None:
        return None
    return current_user(creds, session)


def writer(user: User = Depends(current_user)) -> User:
    """Quien puede apuntar datos o cerrar avisos: admin y técnico; el agricultor solo consulta."""
    if user.role not in ("admin", "tecnico"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Tu usuario solo puede consultar")
    return user


def admin_only(user: User = Depends(current_user)) -> User:
    """Solo el rol admin puede gestionar parcelas, sensores y umbrales."""
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Solo el administrador puede hacer esto")
    return user

def writer(user: User = Depends(current_user)) -> User:
    if user.role not in ("admin", "tecnico"):
        raise HTTPException(403, "Esta cuenta es de solo lectura para esta accion")
    return user

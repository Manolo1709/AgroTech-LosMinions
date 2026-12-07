# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Dependencias comunes: sesión de BD y usuario autenticado."""

import hashlib
import hmac
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import Session, select

from backend import config
from backend.db import get_session
from backend.models import User
from backend.security import decode_token

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class M2MPrincipal:
    """Identidad de servicio con acceso de solo lectura al dashboard."""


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
) -> User | M2MPrincipal | None:
    """Para rutas GET: abiertas si AGRO_PUBLIC_READ=1, si no exigen token."""
    if config.PUBLIC_READ and creds is None:
        return None
    return current_user(creds, session)


def dashboard_access(
    api_key: str | None = Header(default=None, alias="X-API-Key"),
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: Session = Depends(get_session),
) -> User | None:
    """Dashboard para servicios M2M o, sin cambios, usuarios JWT existentes."""
    expected_hash = config.M2M_API_KEY_SHA256
    if api_key is not None:
        supplied_hash = hashlib.sha256(api_key.encode("utf-8")).hexdigest()
        if expected_hash and hmac.compare_digest(supplied_hash, expected_hash):
            return M2MPrincipal()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "API Key no válida", {"WWW-Authenticate": "ApiKey"})
    return reader(creds, session)


def m2m_only(api_key: str | None = Header(default=None, alias="X-API-Key")) -> M2MPrincipal:
    """Autentica llamadas de servicio sin aceptar JWT de usuarios como sustituto."""
    expected_hash = config.M2M_API_KEY_SHA256
    supplied_hash = hashlib.sha256((api_key or "").encode("utf-8")).hexdigest()
    if not api_key or not expected_hash or not hmac.compare_digest(supplied_hash, expected_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "API Key no válida", {"WWW-Authenticate": "ApiKey"})
    return M2MPrincipal()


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

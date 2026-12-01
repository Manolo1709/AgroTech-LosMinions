# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Gestión de usuarios (solo admin): crear, cambiar de rol o de contraseña, y borrar."""

import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlmodel import Session, func, select

from backend import notificar
from backend.api.deps import admin_only
from backend.db import get_session
from backend.models import User
from backend.security import hash_password

ROLES = ("admin", "tecnico", "agricultor")

router = APIRouter(prefix="/api/users", tags=["usuarios (admin)"])


class UserOut(BaseModel):
    id: int
    username: str
    role: str
    email_google: str = ""


def _correo(v):
    """Correo opcional: vacío lo quita; si no, minúsculas y con forma de correo."""
    if v is None:
        return v
    v = v.strip().lower()
    if v and not notificar.email_valido(v):
        raise ValueError("el correo de Google no parece válido")
    return v


class UserIn(BaseModel):
    username: str = Field(description="3-30 caracteres: minúsculas, números, punto, guion o guion bajo")
    password: str = Field(min_length=8, max_length=72)
    role: str = "agricultor"
    email_google: str = ""

    @field_validator("email_google")
    @classmethod
    def _google(cls, v):
        return _correo(v)

    @field_validator("username")
    @classmethod
    def _usuario(cls, v: str) -> str:
        v = v.strip().lower()
        if not re.fullmatch(r"[a-z0-9._-]{3,30}", v):
            raise ValueError("usuario: 3-30 caracteres, minúsculas, números, punto, guion o guion bajo")
        return v

    @field_validator("role")
    @classmethod
    def _rol(cls, v: str) -> str:
        if v not in ROLES:
            raise ValueError("rol: " + ", ".join(ROLES))
        return v


class UserUpdate(BaseModel):
    role: Optional[str] = None
    password: Optional[str] = Field(None, min_length=8, max_length=72)
    email_google: Optional[str] = None

    @field_validator("email_google")
    @classmethod
    def _google(cls, v):
        return _correo(v)

    @field_validator("role")
    @classmethod
    def _rol(cls, v):
        if v is not None and v not in ROLES:
            raise ValueError("rol: " + ", ".join(ROLES))
        return v


def _out(u: User) -> UserOut:
    return UserOut(id=u.id, username=u.username, role=u.role, email_google=u.email_google)


def _libre(session: Session, email: str, salvo: Optional[int] = None) -> None:
    """Una cuenta de Google solo puede pertenecer a un usuario."""
    if not email:
        return
    otro = session.exec(select(User).where(func.lower(User.email_google) == email)).first()
    if otro is not None and otro.id != salvo:
        raise HTTPException(409, "Esa cuenta de Google ya está en otro usuario")


def _admins(session: Session) -> int:
    return session.exec(select(func.count(User.id)).where(User.role == "admin")).one()


@router.get("", response_model=list[UserOut])
def list_users(session: Session = Depends(get_session), _=Depends(admin_only)):
    return [_out(u) for u in session.exec(select(User).order_by(User.username)).all()]


@router.post("", response_model=UserOut, status_code=201)
def create_user(body: UserIn, session: Session = Depends(get_session), _=Depends(admin_only)):
    if session.exec(select(User).where(User.username == body.username)).first():
        raise HTTPException(409, "Ya existe un usuario con ese nombre")
    _libre(session, body.email_google)
    u = User(username=body.username, password_hash=hash_password(body.password), role=body.role, email_google=body.email_google)
    session.add(u)
    session.commit()
    session.refresh(u)
    return _out(u)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserUpdate, session: Session = Depends(get_session), me: User = Depends(admin_only)):
    u = session.get(User, user_id)
    if u is None:
        raise HTTPException(404, "Usuario no encontrado")
    if body.role is not None and body.role != u.role:
        if u.role == "admin" and _admins(session) <= 1:
            raise HTTPException(409, "Tiene que quedar al menos un administrador")
        u.role = body.role
    if body.password is not None:
        u.password_hash = hash_password(body.password)
    if body.email_google is not None:
        _libre(session, body.email_google, salvo=u.id)
        u.email_google = body.email_google
    session.add(u)
    session.commit()
    session.refresh(u)
    return _out(u)


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: int, session: Session = Depends(get_session), me: User = Depends(admin_only)):
    u = session.get(User, user_id)
    if u is None:
        raise HTTPException(404, "Usuario no encontrado")
    if u.id == me.id:
        raise HTTPException(409, "No puedes borrar tu propio usuario")
    if u.role == "admin" and _admins(session) <= 1:
        raise HTTPException(409, "Tiene que quedar al menos un administrador")
    session.delete(u)
    session.commit()

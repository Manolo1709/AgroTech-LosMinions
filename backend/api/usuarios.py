# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Gestion de cuentas personales y sus roles."""

from secrets import token_urlsafe
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, field_validator
from sqlalchemy import delete, func
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from backend import notificar, organization as org
from backend.api.deps import admin_only
from backend.authentication import USERNAME_PATTERN, new_password_problem
from backend.api.mobile import commit_unique
from backend.db import get_session
from backend.models import AccessGrant, AlertSeen, EmailDelivery, FolderParcel, ParcelAccess, PersonalFolder, PushDelivery, PushDevice, User
from backend.schemas import ApiInput
from backend.security import hash_password

router = APIRouter(prefix="/api/users", tags=["usuarios (admin)"])


def _correo(value):
    """Cuenta de Google opcional: vacia la quita; si no, en minusculas y con forma de correo."""
    if value is None:
        return value
    value = value.strip().lower()
    if value and not notificar.email_valido(value):
        raise ValueError("el correo de Google no parece valido")
    return value


class AccountIn(ApiInput):
    username: str = Field(pattern=f"^{USERNAME_PATTERN}$")
    password: str = Field(min_length=10, max_length=72)
    role: Literal["admin", "tecnico", "agricultor"] = "agricultor"
    email_google: str = ""

    @field_validator("email_google")
    @classmethod
    def _google(cls, value):
        return _correo(value)

    @field_validator("username", mode="before")
    @classmethod
    def normalize_username(cls, value):
        return value.strip().lower() if isinstance(value, str) else value


class AccountUpdate(ApiInput):
    role: Literal["admin", "tecnico", "agricultor"] | None = None
    password: str | None = Field(default=None, min_length=10, max_length=72)
    email_google: str | None = None

    @field_validator("email_google")
    @classmethod
    def _google(cls, value):
        return _correo(value)


def _account_out(user: User) -> dict:
    return {"id": user.id, "username": user.username, "role": user.role, "email_google": user.email_google}


def _libre(session: Session, email: str, salvo: int | None = None) -> None:
    """Una cuenta de Google solo puede pertenecer a un usuario."""
    if not email:
        return
    otro = session.exec(select(User).where(func.lower(User.email_google) == email)).first()
    if otro is not None and otro.id != salvo:
        raise HTTPException(409, "Esa cuenta de Google ya esta en otro usuario")


def _account(session: Session, user_id: int) -> User:
    account = session.get(User, user_id)
    if account is None or account.role not in ("admin", "tecnico", "agricultor"):
        raise HTTPException(404, "Cuenta no encontrada")
    return account


def _check_admins(session: Session, user: User, me: User) -> None:
    if user.role != "admin":
        return
    if user.id == me.id:
        raise HTTPException(409, "No puedes quitar tu propio acceso de administrador")
    admins = session.exec(select(func.count(User.id)).where(User.role == "admin")).one()
    if admins <= 1:
        raise HTTPException(409, "Tiene que quedar al menos un administrador")


@router.get("")
def list_users(session: Session = Depends(get_session), _=Depends(admin_only)):
    users = session.exec(select(User).where(User.role.in_(("admin", "tecnico", "agricultor"))).order_by(User.username))
    return [_account_out(user) for user in users]


@router.post("", status_code=201)
def create_user(body: AccountIn, session: Session = Depends(get_session), me: User = Depends(admin_only)):
    org.lock_permissions(session, me)
    admin_only(me)
    if problem := new_password_problem(body.password):
        raise HTTPException(422, problem)
    _libre(session, body.email_google)
    user = User(username=body.username, password_hash=hash_password(body.password), role=body.role, email_google=body.email_google)
    session.add(user)
    try:
        session.flush()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(409, "Ese nombre de usuario ya existe") from error
    org.redeem_invites(session, user)
    commit_unique(session, "La cuenta cambió. Actualiza e inténtalo de nuevo")
    return _account_out(user)


@router.patch("/{user_id}")
def update_user(user_id: int, body: AccountUpdate, session: Session = Depends(get_session), me: User = Depends(admin_only)):
    org.lock_permissions(session, me)
    admin_only(me)
    user = _account(session, user_id)
    if body.role is not None and body.role != user.role:
        _check_admins(session, user, me)
        user.role = body.role
        user.session_version = token_urlsafe(24)
    if body.password is not None:
        if problem := new_password_problem(body.password):
            raise HTTPException(422, problem)
        user.password_hash = hash_password(body.password)
    if body.email_google is not None:
        _libre(session, body.email_google, salvo=user.id)
        user.email_google = body.email_google
    org.redeem_invites(session, user)
    org.prune_folders(session, {user.id})
    session.commit()
    return _account_out(user)


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: int, session: Session = Depends(get_session), me: User = Depends(admin_only)):
    org.lock_permissions(session, me)
    admin_only(me)
    user = _account(session, user_id)
    if user.id == me.id:
        raise HTTPException(409, "No puedes borrar tu propio usuario")
    _check_admins(session, user, me)
    for grant in session.exec(select(AccessGrant).where(AccessGrant.user_id == user_id)):
        org.check_last_admin(session, grant)
    for model in (AccessGrant, FolderParcel, PersonalFolder, ParcelAccess, AlertSeen, EmailDelivery, PushDevice, PushDelivery):
        session.exec(delete(model).where(model.user_id == user_id))
    session.delete(user)
    session.commit()

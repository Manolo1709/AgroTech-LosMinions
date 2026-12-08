"""Perfil personal y cambio de contraseña, compartidos por la web y la API."""

from typing import Annotated

from fastapi import HTTPException
from pydantic import Field, StringConstraints
from sqlmodel import Session

from backend import limite, organization
from backend.access import PERSONAL_ROLES, token_user
from backend.authentication import new_password_problem
from backend.models import User
from backend.schemas import ApiInput
from backend.security import hash_password, verify_password


class ProfileIn(ApiInput):
    display_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class PasswordIn(ApiInput):
    current_password: str = Field(min_length=1, max_length=72)
    new_password: str = Field(min_length=10, max_length=72)


def personal(session: Session, token: str, *, write: bool = False) -> User:
    if write:
        organization.lock_permissions(session)
    user = token_user(session, token)
    if user is None:
        raise HTTPException(401, "Vuelve a iniciar sesión")
    if user.role not in PERSONAL_ROLES:
        raise HTTPException(403, "Usa una cuenta personal de Tilth")
    return user


def save_profile(session: Session, token: str, data: ProfileIn) -> User:
    user = personal(session, token, write=True)
    user.display_name = data.display_name
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def change_password(session: Session, token: str, data: PasswordIn, ip: str) -> None:
    user = personal(session, token, write=True)
    if problem := new_password_problem(data.new_password):
        raise HTTPException(422, problem)
    if data.current_password == data.new_password:
        raise HTTPException(422, "Usa una contraseña diferente a la actual")
    address = f"password:ip:{ip}"
    account = f"password:user:{user.id}"
    wait = max(limite.espera(address), limite.espera(account, limite.MAX_FALLOS_CUENTA))
    if wait:
        raise HTTPException(429, limite.mensaje_espera(wait), {"Retry-After": str(wait)})
    if len(data.current_password.encode()) > 72 or not verify_password(data.current_password, user.password_hash):
        limite.anotar_fallo(address)
        limite.anotar_fallo(account)
        raise HTTPException(400, "La contraseña actual no es correcta")
    user.password_hash = hash_password(data.new_password)
    session.add(user)
    session.commit()
    limite.anotar_acierto(address)
    limite.anotar_acierto(account)

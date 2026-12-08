"""Operaciones que una cuenta personal puede hacer sobre sí misma."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials
from sqlmodel import Session

from backend import account, limite
from backend.api.deps import bearer
from backend.db import get_session
from backend.models import User

router = APIRouter(prefix="/api/me", tags=["cuenta personal"])
DB = Annotated[Session, Depends(get_session)]


def session_token(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> str:
    if credentials is None:
        raise HTTPException(401, "Falta el token", {"WWW-Authenticate": "Bearer"})
    return credentials.credentials


Token = Annotated[str, Depends(session_token)]


def profile(user: User) -> dict[str, str]:
    return {"username": user.username, "display_name": user.display_name}


@router.get("")
def get_profile(session: DB, token: Token):
    return profile(account.personal(session, token))


@router.patch("/profile")
def update_profile(body: account.ProfileIn, session: DB, token: Token):
    return profile(account.save_profile(session, token, body))


@router.post("/password", status_code=204)
def update_password(body: account.PasswordIn, request: Request, session: DB, token: Token):
    ip = limite.ip_real(request.client.host if request.client else "", request.headers)
    account.change_password(session, token, body, ip)

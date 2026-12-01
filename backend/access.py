
"""Permisos compartidos por la API y el tablero web."""

from fastapi import HTTPException
from sqlmodel import Session, select

from backend.models import Parcel, ParcelAccess, User
from backend.security import decode_token


def token_user(session: Session, token: str) -> User | None:
    payload = decode_token(token) if token else None
    if not payload or not payload.get("sub"):
        return None
    return session.exec(select(User).where(User.username == payload["sub"])).first()


def permissions(session: Session, user: User | None, parcel_id: int) -> dict[str, bool]:
    if user is not None and user.role == "admin":
        return dict(edit_parcel=True, edit_limits=True, link_sensors=True)
    grant = session.get(ParcelAccess, (user.id, parcel_id)) if user is not None else None
    if grant is None:
        return {}
    return {key: getattr(grant, key) for key in ("edit_parcel", "edit_limits", "link_sensors")}


def visible_parcels(session: Session, user: User | None, *, demo: bool = False) -> set[int]:
    if (user is None and demo) or (user is not None and (user.role == "admin" or (demo and user.role == "simulator"))):
        return set(session.exec(select(Parcel.id)).all())
    if user is None:
        return set()
    return set(session.exec(select(ParcelAccess.parcel_id).where(ParcelAccess.user_id == user.id)).all())


def require_parcel(session: Session, user: User | None, parcel_id: int, permission: str | None = None,
                   *, demo: bool = False) -> None:
    if permission is None:
        allowed = parcel_id in visible_parcels(session, user, demo=demo)
    else:
        allowed = permissions(session, user, parcel_id).get(permission, False)
    if not allowed:
        raise HTTPException(403, "No tienes permiso para esta parcela")

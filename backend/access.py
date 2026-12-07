"""Permisos efectivos compartidos por FastAPI y Reflex."""

from typing import Literal

from fastapi import HTTPException
from datetime import datetime, timezone

from sqlalchemy import and_, delete
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from backend.models import AccessGrant, GroupParcel, Holding, Parcel, ParcelGroup, RevokedSession, User
from backend.security import decode_token, session_matches

Role = Literal["lector", "revisor", "editor", "admin"]
Scope = Literal["holding", "group", "parcel"]
ROLE_RANK = {"lector": 1, "revisor": 2, "editor": 3, "admin": 4}
PERMISSION_ROLE = {
    "review": "revisor", "write": "editor", "edit_parcel": "admin",
    "edit_limits": "admin", "link_sensors": "admin",
}
PERSONAL_ROLES = ("admin", "tecnico", "agricultor")
DEFAULT_HOLDING = "default"


def token_user(session: Session, token: str) -> User | None:
    payload = decode_token(token) if token else None
    if not payload or not payload.get("sub"):
        return None
    revoked = select(RevokedSession.token_id).where(RevokedSession.token_id == payload["jti"]).exists()
    user = session.exec(select(User).where(User.username == payload["sub"], ~revoked)).first()
    return user if user is not None and session_matches(user, payload) else None


def revoke_session(session: Session, token: str) -> None:
    payload = decode_token(token)
    if not payload or session.get(RevokedSession, payload["jti"]) is not None:
        return
    session.exec(delete(RevokedSession).where(RevokedSession.expires_at <= datetime.now(timezone.utc)))
    session.add(RevokedSession(token_id=payload["jti"], expires_at=datetime.fromtimestamp(payload["exp"], timezone.utc)))
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        if session.get(RevokedSession, payload["jti"]) is None:
            raise


def scope_column(scope: Scope):
    return {"holding": AccessGrant.holding_id, "group": AccessGrant.group_id, "parcel": AccessGrant.parcel_id}[scope]


def grant_query(scope: Scope, scope_id: int):
    return select(AccessGrant).where(scope_column(scope) == scope_id)


def direct_rank(session: Session, user: User, scope: Scope, scope_id: int) -> int:
    role = session.exec(select(AccessGrant.role).where(
        scope_column(scope) == scope_id, AccessGrant.user_id == user.id,
    )).first()
    return ROLE_RANK.get(role, 0)


def _parcel_grants(user_id: int, parcel_id: int | None = None):
    base = select(Parcel.id, AccessGrant.role).where(AccessGrant.user_id == user_id)
    if parcel_id is not None:
        base = base.where(Parcel.id == parcel_id)
    holding = base.join(AccessGrant, Parcel.holding_id == AccessGrant.holding_id)
    group = (base.join(GroupParcel, Parcel.id == GroupParcel.parcel_id)
             .join(ParcelGroup, and_(ParcelGroup.id == GroupParcel.group_id, ParcelGroup.holding_id == Parcel.holding_id))
             .join(AccessGrant, GroupParcel.group_id == AccessGrant.group_id))
    parcel = base.join(AccessGrant, Parcel.id == AccessGrant.parcel_id)
    return holding.union_all(group, parcel)


def parcel_ranks(session: Session, user: User | None, *, demo: bool = False) -> dict[int, int]:
    if user is not None and user.role == "admin":
        return dict.fromkeys(session.exec(select(Parcel.id)), ROLE_RANK["admin"])
    if demo and (user is None or user.role == "simulator"):
        parcels = select(Parcel.id).join(Holding).where(Holding.system_key == DEFAULT_HOLDING)
        return dict.fromkeys(session.exec(parcels), ROLE_RANK["lector"])
    if user is None or user.role not in PERSONAL_ROLES:
        return {}

    ranks: dict[int, int] = {}
    for parcel_id, role in session.execute(_parcel_grants(user.id)):
        ranks[parcel_id] = max(ranks.get(parcel_id, 0), ROLE_RANK[role])
    return ranks


def parcel_rank(session: Session, user: User | None, parcel_id: int, *, demo: bool = False) -> int:
    parcel = session.get(Parcel, parcel_id)
    if parcel is None:
        return 0
    if user is not None and user.role == "admin":
        return ROLE_RANK["admin"]
    if demo and (user is None or user.role == "simulator"):
        holding = session.get(Holding, parcel.holding_id) if parcel.holding_id is not None else None
        return ROLE_RANK["lector"] if holding and holding.system_key == DEFAULT_HOLDING else 0
    if user is None or user.role not in PERSONAL_ROLES:
        return 0

    return max((ROLE_RANK[role] for _, role in session.execute(_parcel_grants(user.id, parcel_id))), default=0)


def permissions(session: Session, user: User | None, parcel_id: int) -> dict[str, bool]:
    rank = parcel_rank(session, user, parcel_id)
    return {key: rank >= ROLE_RANK[role] for key, role in PERMISSION_ROLE.items()} if rank else {}


def visible_parcels(session: Session, user: User | None, *, demo: bool = False,
                    minimum: Role = "lector") -> set[int]:
    return {pid for pid, rank in parcel_ranks(session, user, demo=demo).items() if rank >= ROLE_RANK[minimum]}


def require_parcel(session: Session, user: User | None, parcel_id: int, permission: str | None = None,
                   *, demo: bool = False) -> None:
    if session.get(Parcel, parcel_id) is None:
        raise HTTPException(404, "Parcela no encontrada")
    minimum = ROLE_RANK[PERMISSION_ROLE[permission]] if permission else ROLE_RANK["lector"]
    if parcel_rank(session, user, parcel_id, demo=demo) < minimum:
        raise HTTPException(403, "No tienes permiso para esta parcela")

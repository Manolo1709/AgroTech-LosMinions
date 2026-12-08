"""Explotaciones, grupos, invitaciones y carpetas personales."""

from fastapi import HTTPException
from sqlalchemy import delete, func, text
from sqlmodel import Session, col, select

from backend.access import (
    DEFAULT_HOLDING, PERSONAL_ROLES, ROLE_RANK, Role, Scope, direct_rank,
    grant_query, parcel_rank, parcel_ranks, require_parcel, scope_column, visible_parcels,
)
from backend.cultivos import kc_de
from backend.models import (
    AccessGrant, FolderParcel, GroupParcel, Holding, Parcel, ParcelAccess,
    ParcelGroup, PersonalFolder, User,
)
from backend.notificar import email_valido


def lock_permissions(session: Session, actor: User | None = None) -> None:
    """Serializa las comprobaciones y escrituras de permisos con el bloqueo de SQLite."""
    session.execute(text("UPDATE holdings SET name = name WHERE 0"))
    if actor is not None and session.get(User, actor.id, populate_existing=True) is None:
        raise HTTPException(401, "Usuario no encontrado")


def require_personal(user: User) -> None:
    if user.role not in PERSONAL_ROLES:
        raise HTTPException(403, "Esta acción requiere una cuenta personal")


def require_scope_admin(session: Session, user: User, scope: Scope, scope_id: int):
    require_personal(user)
    model = {"holding": Holding, "group": ParcelGroup, "parcel": Parcel}.get(scope)
    if model is None:
        raise HTTPException(422, "Elige primero dónde quieres gestionar los accesos")
    target = session.get(model, scope_id)
    if target is None:
        raise HTTPException(404, "No se encontró el ámbito del acceso")
    if user.role == "admin":
        return target
    rank = parcel_rank(session, user, scope_id) if scope == "parcel" else direct_rank(session, user, scope, scope_id)
    if scope == "group":
        rank = max(rank, direct_rank(session, user, "holding", target.holding_id))
    if rank < ROLE_RANK["admin"]:
        raise HTTPException(403, "Necesitas administrar este ámbito")
    return target


def new_holding(session: Session, user: User, name: str) -> Holding:
    require_personal(user)
    holding = Holding(name=name)
    session.add(holding)
    session.flush()
    session.add(AccessGrant(holding_id=holding.id, user_id=user.id, role="admin"))
    return holding


def find_default_holding(session: Session) -> Holding | None:
    return session.exec(select(Holding).where(Holding.system_key == DEFAULT_HOLDING)).first()


def default_holding(session: Session) -> Holding | None:
    holding = find_default_holding(session)
    if holding is not None:
        return holding
    admins = list(session.exec(select(User.id).where(User.role == "admin")))
    if not admins:
        return None
    holding = Holding(name="Explotación por defecto", system_key=DEFAULT_HOLDING)
    session.add(holding)
    session.flush()
    session.add_all(AccessGrant(holding_id=holding.id, user_id=uid, role="admin") for uid in admins)
    session.flush()
    return holding


def legacy_role(user: User, flags: bool) -> Role:
    return "admin" if flags else ("editor" if user.role == "tecnico" else "lector")


def migrate_legacy_access(session: Session) -> None:
    lock_permissions(session)
    for parcel in session.exec(select(Parcel).where(col(Parcel.kc).is_(None))):
        parcel.kc = kc_de(parcel.crop)
    orphans = list(session.exec(select(Parcel).where(col(Parcel.holding_id).is_(None))))
    if orphans:
        holding = default_holding(session)
        if holding is None:
            # Una instalación sin administrador todavía puede crearlo con backend.create_admin.
            return
        for parcel in orphans:
            parcel.holding_id = holding.id

    for old in session.exec(select(ParcelAccess)).all():
        user = session.get(User, old.user_id)
        if user is not None and session.get(Parcel, old.parcel_id) is not None:
            query = grant_query("parcel", old.parcel_id).where(AccessGrant.user_id == old.user_id)
            if session.exec(query).first() is None:
                flags = old.edit_parcel or old.edit_limits or old.link_sensors
                session.add(AccessGrant(user_id=old.user_id, parcel_id=old.parcel_id, role=legacy_role(user, flags)))
        session.delete(old)
    session.commit()


def parcel_holding(session: Session, user: User, holding_id: int | None) -> int:
    require_personal(user)
    if holding_id is not None:
        return require_scope_admin(session, user, "holding", holding_id).id
    # Compatibilidad con clientes anteriores que no envían explotación.
    if user.role == "admin":
        return default_holding(session).id
    ids = list(session.exec(select(AccessGrant.holding_id).where(
        AccessGrant.user_id == user.id, AccessGrant.role == "admin", col(AccessGrant.holding_id).is_not(None),
    )))
    if len(ids) > 1:
        raise HTTPException(422, "Elige la explotación de la parcela")
    return ids[0] if ids else new_holding(session, user, f"Explotación de {user.username}").id


def require_parcel_owner(session: Session, user: User, parcel_id: int) -> None:
    parcel = require_scope_admin(session, user, "parcel", parcel_id)
    if user.role != "admin":
        require_scope_admin(session, user, "holding", parcel.holding_id)


def check_last_admin(session: Session, grant: AccessGrant) -> None:
    if grant.role != "admin" or grant.holding_id is None or grant.user_id is None:
        return
    other = session.exec(select(AccessGrant.id).where(
        AccessGrant.holding_id == grant.holding_id, AccessGrant.role == "admin",
        col(AccessGrant.user_id).is_not(None), AccessGrant.user_id != grant.user_id,
    )).first()
    if other is None:
        raise HTTPException(409, "La explotación debe conservar al menos un administrador")


def save_grant(session: Session, actor: User, scope: Scope, scope_id: int, role: Role, *,
               user_id: int | None = None, email: str | None = None, upgrade_only: bool = False) -> AccessGrant:
    require_scope_admin(session, actor, scope, scope_id)
    if user_id is not None:
        user = session.get(User, user_id)
        if user is None or user.role not in PERSONAL_ROLES:
            raise HTTPException(404, "Cuenta no encontrada")
        principal = AccessGrant.user_id == user_id
    else:
        principal = AccessGrant.email == email
    grant = session.exec(grant_query(scope, scope_id).where(principal)).first()
    previous = ROLE_RANK[grant.role] if grant else 0
    if user_id == actor.id and ROLE_RANK[role] > previous:
        raise HTTPException(403, "No puedes aumentar tu propio acceso")
    if grant is None:
        grant = AccessGrant(**{f"{scope}_id": scope_id}, user_id=user_id, email=email, role=role)
    elif ROLE_RANK[role] < previous and not upgrade_only:
        check_last_admin(session, grant)
        grant.role = role
    elif ROLE_RANK[role] > previous:
        grant.role = role
    session.add(grant)
    session.flush()
    return grant


def remove_grant(session: Session, grant: AccessGrant) -> None:
    check_last_admin(session, grant)
    session.delete(grant)
    session.flush()
    if grant.user_id is not None:
        prune_folders(session, {grant.user_id})


def invite(session: Session, actor: User, scope: Scope, scope_id: int, email: str, role: Role) -> AccessGrant:
    email = email.strip().lower()
    if not email_valido(email):
        raise HTTPException(422, "Introduce un correo válido")
    # El correo de avisos es editable y no acredita la identidad del destinatario.
    user = session.exec(select(User).where(func.lower(User.email_google) == email)).first()
    if user is not None:
        return save_grant(session, actor, scope, scope_id, role, user_id=user.id, upgrade_only=True)
    return save_grant(session, actor, scope, scope_id, role, email=email)


def redeem_invites(session: Session, user: User) -> None:
    email = user.email_google.strip().lower()
    if not email:
        return
    for grant in session.exec(select(AccessGrant).where(AccessGrant.email == email)).all():
        scope, scope_id = next((scope, key) for scope, key in (
            ("holding", grant.holding_id), ("group", grant.group_id), ("parcel", grant.parcel_id),
        ) if key is not None)
        existing = session.exec(grant_query(scope, scope_id).where(AccessGrant.user_id == user.id)).first()
        if existing is None:
            grant.user_id, grant.email = user.id, None
        else:
            if ROLE_RANK[grant.role] > ROLE_RANK[existing.role]:
                existing.role = grant.role
            session.delete(grant)


def group_users(session: Session, group_id: int) -> set[int]:
    return set(session.exec(select(AccessGrant.user_id).where(
        AccessGrant.group_id == group_id, col(AccessGrant.user_id).is_not(None),
    )))


def change_group_parcel(session: Session, actor: User, group_id: int, parcel_id: int, include: bool) -> None:
    group = session.get(ParcelGroup, group_id)
    if group is None:
        raise HTTPException(404, "Grupo no encontrado")
    require_scope_admin(session, actor, "holding", group.holding_id)
    parcel = session.get(Parcel, parcel_id)
    if parcel is None or parcel.holding_id != group.holding_id:
        raise HTTPException(422, "La parcela debe pertenecer a la misma explotación")
    membership = session.get(GroupParcel, (group_id, parcel_id))
    if include and membership is None:
        session.add(GroupParcel(group_id=group_id, parcel_id=parcel_id))
    elif not include and membership is not None:
        session.delete(membership)
        session.flush()
        prune_folders(session, group_users(session, group_id))


def prune_folders(session: Session, user_ids: set[int]) -> None:
    for uid in user_ids:
        parcels = visible_parcels(session, session.get(User, uid))
        session.exec(delete(FolderParcel).where(FolderParcel.user_id == uid, col(FolderParcel.parcel_id).not_in(parcels)))


def personal_folder(session: Session, user: User, folder_id: int) -> PersonalFolder:
    folder = session.get(PersonalFolder, folder_id)
    if folder is None or folder.user_id != user.id:
        raise HTTPException(404, "Carpeta no encontrada")
    return folder


def save_folder(session: Session, user: User, name: str, parent_id: int | None,
                folder: PersonalFolder | None = None) -> PersonalFolder:
    require_personal(user)
    ancestor = parent_id
    while ancestor is not None:
        if folder is not None and ancestor == folder.id:
            raise HTTPException(422, "Una carpeta no puede contenerse a sí misma")
        ancestor = personal_folder(session, user, ancestor).parent_id
    if folder is None:
        folder = PersonalFolder(user_id=user.id, name=name, parent_id=parent_id)
    else:
        folder.name, folder.parent_id = name, parent_id
    session.add(folder)
    return folder


def delete_folder(session: Session, user: User, folder: PersonalFolder) -> None:
    children = session.exec(select(PersonalFolder).where(
        PersonalFolder.user_id == user.id, PersonalFolder.parent_id == folder.id,
    )).all()
    for child in children:
        child.parent_id = folder.parent_id
    session.flush()
    session.exec(delete(FolderParcel).where(FolderParcel.folder_id == folder.id))
    session.delete(folder)


def file_parcel(session: Session, user: User, parcel_id: int, folder_id: int | None) -> None:
    require_personal(user)
    placement = session.get(FolderParcel, (user.id, parcel_id))
    if folder_id is None:
        if placement is not None:
            session.delete(placement)
        return
    require_parcel(session, user, parcel_id)
    personal_folder(session, user, folder_id)
    if placement is None:
        session.add(FolderParcel(user_id=user.id, parcel_id=parcel_id, folder_id=folder_id))
    else:
        placement.folder_id = folder_id

def delete_group(session: Session, actor: User, group_id: int) -> None:
    group = session.get(ParcelGroup, group_id)
    if group is None:
        raise HTTPException(404, "Grupo no encontrado")
    require_scope_admin(session, actor, "holding", group.holding_id)
    users = group_users(session, group_id)
    session.exec(delete(AccessGrant).where(AccessGrant.group_id == group_id))
    session.exec(delete(GroupParcel).where(GroupParcel.group_id == group_id))
    session.delete(group)
    session.flush()
    prune_folders(session, users)


def folder_placements(session: Session, user: User) -> list[FolderParcel]:
    visible = visible_parcels(session, user)
    return list(session.exec(select(FolderParcel).where(
        FolderParcel.user_id == user.id, col(FolderParcel.parcel_id).in_(visible),
    )))


def access_entries(session: Session, actor: User, scope: Scope, scope_id: int) -> list[dict]:
    require_scope_admin(session, actor, scope, scope_id)
    query = (select(AccessGrant, User.username).outerjoin(User, AccessGrant.user_id == User.id)
             .where(scope_column(scope) == scope_id).order_by(AccessGrant.id))
    return [
        {"id": grant.id, "role": grant.role, "user_id": grant.user_id, "email": grant.email, "username": username}
        for grant, username in session.exec(query)
    ]


def scoped_entry(session: Session, scope: Scope, scope_id: int, grant_id: int) -> AccessGrant:
    grant = session.exec(grant_query(scope, scope_id).where(AccessGrant.id == grant_id)).first()
    if grant is None:
        raise HTTPException(404, "Acceso no encontrado")
    return grant


def organization_view(session: Session, user: User) -> dict:
    require_personal(user)
    ranks = parcel_ranks(session, user)
    direct = list(session.exec(select(AccessGrant).where(AccessGrant.user_id == user.id)))
    holding_roles = {grant.holding_id: grant.role for grant in direct if grant.holding_id is not None}
    group_roles = {grant.group_id: grant.role for grant in direct if grant.group_id is not None}
    global_admin = user.role == "admin"
    labels = {rank: role for role, rank in ROLE_RANK.items()}

    parcel_query = select(Parcel).where(col(Parcel.id).in_(ranks)).order_by(Parcel.name, Parcel.id)
    parcels = [
        {"id": p.id, "name": p.name, "holding_id": p.holding_id, "role": labels[ranks[p.id]]}
        for p in session.exec(parcel_query)
    ]
    group_query = select(ParcelGroup).order_by(ParcelGroup.name, ParcelGroup.id)
    if not global_admin:
        group_query = group_query.where(
            col(ParcelGroup.holding_id).in_(holding_roles) | col(ParcelGroup.id).in_(group_roles),
        )
    groups = []
    for group in session.exec(group_query):
        inherited = "admin" if global_admin else holding_roles.get(group.holding_id)
        role = max((role for role in (inherited, group_roles.get(group.id)) if role), key=ROLE_RANK.__getitem__)
        groups.append({
            "id": group.id, "name": group.name, "holding_id": group.holding_id, "role": role,
            "can_manage_members": inherited == "admin",
        })

    holder_ids = set(holding_roles) | {item["holding_id"] for item in parcels + groups}
    holding_query = select(Holding).order_by(Holding.name, Holding.id)
    if not global_admin:
        holding_query = holding_query.where(col(Holding.id).in_(holder_ids))
    holdings = [{"id": h.id, "name": h.name, "role": "admin" if global_admin else holding_roles.get(h.id)}
                for h in session.exec(holding_query)]
    group_parcels = list(session.exec(select(GroupParcel).where(
        col(GroupParcel.group_id).in_([g["id"] for g in groups]),
        col(GroupParcel.parcel_id).in_(ranks),
    )))
    return {"holdings": holdings, "groups": groups, "parcels": parcels, "group_parcels": group_parcels}

"""API de explotaciones, grupos, accesos y carpetas personales."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StringConstraints
from sqlmodel import Session, select

from backend import notificar, organization as org
from backend.access import Role, Scope
from backend.api.deps import current_user
from backend.db import get_session
from backend.models import AccessGrant, ParcelGroup, PersonalFolder, User

router = APIRouter(prefix="/api", tags=["organización"])
DB = Annotated[Session, Depends(get_session)]
Actor = Annotated[User, Depends(current_user)]


class NameIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class FolderIn(NameIn):
    parent_id: int | None = Field(default=None, gt=0)


class FolderPlacement(BaseModel):
    folder_id: int | None = Field(gt=0)


class GrantRole(BaseModel):
    role: Role


class InviteIn(GrantRole):
    email: str = Field(max_length=120)


class HoldingOut(BaseModel):
    id: int
    name: str


@router.get("/organization")
def organization(session: DB, actor: Actor):
    return org.organization_view(session, actor)


@router.post("/holdings", response_model=HoldingOut, status_code=201)
def create_holding(body: NameIn, session: DB, actor: Actor):
    org.lock_permissions(session, actor)
    holding = org.new_holding(session, actor, body.name)
    session.commit()
    session.refresh(holding)
    return holding


@router.patch("/holdings/{holding_id}", response_model=HoldingOut)
def rename_holding(holding_id: int, body: NameIn, session: DB, actor: Actor):
    org.lock_permissions(session, actor)
    holding = org.require_scope_admin(session, actor, "holding", holding_id)
    holding.name = body.name
    session.commit()
    session.refresh(holding)
    return holding


@router.post("/holdings/{holding_id}/groups", response_model=ParcelGroup, status_code=201)
def create_group(holding_id: int, body: NameIn, session: DB, actor: Actor):
    org.lock_permissions(session, actor)
    org.require_scope_admin(session, actor, "holding", holding_id)
    group = ParcelGroup(holding_id=holding_id, name=body.name)
    session.add(group)
    session.commit()
    session.refresh(group)
    return group


@router.patch("/groups/{group_id}", response_model=ParcelGroup)
def rename_group(group_id: int, body: NameIn, session: DB, actor: Actor):
    org.lock_permissions(session, actor)
    group = org.require_scope_admin(session, actor, "group", group_id)
    group.name = body.name
    session.commit()
    session.refresh(group)
    return group


@router.delete("/groups/{group_id}", status_code=204)
def delete_group(group_id: int, session: DB, actor: Actor):
    org.lock_permissions(session, actor)
    org.delete_group(session, actor, group_id)
    session.commit()


@router.put("/groups/{group_id}/parcels/{parcel_id}", status_code=204)
def add_to_group(group_id: int, parcel_id: int, session: DB, actor: Actor):
    org.lock_permissions(session, actor)
    org.change_group_parcel(session, actor, group_id, parcel_id, True)
    session.commit()


@router.delete("/groups/{group_id}/parcels/{parcel_id}", status_code=204)
def remove_from_group(group_id: int, parcel_id: int, session: DB, actor: Actor):
    org.lock_permissions(session, actor)
    org.change_group_parcel(session, actor, group_id, parcel_id, False)
    session.commit()


@router.get("/access/{scope}/{scope_id}")
def list_access(scope: Scope, scope_id: int, session: DB, actor: Actor):
    return org.access_entries(session, actor, scope, scope_id)


@router.put("/access/{scope}/{scope_id}/users/{user_id}", response_model=AccessGrant)
def grant_user(scope: Scope, scope_id: int, user_id: int, body: GrantRole, session: DB, actor: Actor):
    org.lock_permissions(session, actor)
    grant = org.save_grant(session, actor, scope, scope_id, body.role, user_id=user_id)
    session.commit()
    session.refresh(grant)
    return grant


@router.post("/access/{scope}/{scope_id}/invite", response_model=AccessGrant)
def invite_user(scope: Scope, scope_id: int, body: InviteIn, session: DB, actor: Actor):
    org.lock_permissions(session, actor)
    grant = org.invite(session, actor, scope, scope_id, body.email, body.role)
    session.commit()
    session.refresh(grant)
    notificar.enviar_invitacion(body.email.strip().lower(), actor.id)
    return grant


@router.patch("/access/{scope}/{scope_id}/{grant_id}", response_model=AccessGrant)
def update_grant(scope: Scope, scope_id: int, grant_id: int, body: GrantRole, session: DB, actor: Actor):
    org.lock_permissions(session, actor)
    org.require_scope_admin(session, actor, scope, scope_id)
    previous = org.scoped_entry(session, scope, scope_id, grant_id)
    grant = org.save_grant(session, actor, scope, scope_id, body.role, user_id=previous.user_id, email=previous.email)
    session.commit()
    session.refresh(grant)
    return grant


@router.delete("/access/{scope}/{scope_id}/{grant_id}", status_code=204)
def revoke_access(scope: Scope, scope_id: int, grant_id: int, session: DB, actor: Actor):
    org.lock_permissions(session, actor)
    org.require_scope_admin(session, actor, scope, scope_id)
    org.remove_grant(session, org.scoped_entry(session, scope, scope_id, grant_id))
    session.commit()


@router.get("/folders")
def list_folders(session: DB, actor: Actor):
    org.require_personal(actor)
    folders = session.exec(select(PersonalFolder).where(PersonalFolder.user_id == actor.id)
                           .order_by(PersonalFolder.name, PersonalFolder.id)).all()
    return {"folders": folders, "parcels": org.folder_placements(session, actor)}


@router.post("/folders", response_model=PersonalFolder, status_code=201)
def create_folder(body: FolderIn, session: DB, actor: Actor):
    org.lock_permissions(session, actor)
    folder = org.save_folder(session, actor, body.name, body.parent_id)
    session.commit()
    session.refresh(folder)
    return folder


@router.put("/folders/{folder_id}", response_model=PersonalFolder)
def edit_folder(folder_id: int, body: FolderIn, session: DB, actor: Actor):
    org.lock_permissions(session, actor)
    folder = org.personal_folder(session, actor, folder_id)
    org.save_folder(session, actor, body.name, body.parent_id, folder)
    session.commit()
    session.refresh(folder)
    return folder


@router.delete("/folders/{folder_id}", status_code=204)
def delete_folder(folder_id: int, session: DB, actor: Actor):
    org.lock_permissions(session, actor)
    org.delete_folder(session, actor, org.personal_folder(session, actor, folder_id))
    session.commit()


@router.put("/folder-parcels/{parcel_id}", status_code=204)
def place_parcel(parcel_id: int, body: FolderPlacement, session: DB, actor: Actor):
    org.lock_permissions(session, actor)
    org.file_parcel(session, actor, parcel_id, body.folder_id)
    session.commit()

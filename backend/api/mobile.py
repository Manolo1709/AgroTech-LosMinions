
"""Configuración de cuentas, límites, sensores y avisos de Tilth."""

from base64 import b64decode, b64encode
from binascii import Error as Base64Error
from hashlib import sha256
from secrets import token_urlsafe
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import Field
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from backend import config, fotos, limits, organization as org
from backend.access import grant_query, require_parcel
from backend.api.deps import admin_only, current_user, reader
from backend.cultivos import CULTIVOS, SUELOS
from backend.db import get_session
from backend.models import AccessGrant, Parcel, ParcelImage, ParcelLimit, PushDevice, Sensor, SensorClaim, User, utcnow
from backend.security import hash_password
from backend.schemas import ApiInput

router = APIRouter(prefix="/api", tags=["configuración Tilth"])


class GrantIn(ApiInput):
    edit_parcel: bool = False
    edit_limits: bool = False
    link_sensors: bool = False


class LimitsIn(ApiInput):
    threshold_low: float | None = None
    threshold_high: float | None = None
    range_low: float | None = None
    range_high: float | None = None


class OverrideIn(LimitsIn):
    enabled: bool


class ProvisionIn(ApiInput):
    sensor_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{1,19}$")
    sensor_type: Literal["temperatura", "humedad_suelo", "luminosidad", "humedad_ambiente", "ph"]
    unit: str = Field(min_length=1, max_length=12)
    expected_seconds: int = Field(ge=5, le=86400)


class ClaimIn(ApiInput):
    code: str = Field(min_length=12, max_length=100)


class TokenIn(ApiInput):
    token: str = Field(min_length=10, max_length=4096)


def commit_unique(session: Session, message: str) -> None:
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(409, message) from error


@router.get("/catalog")
def catalog(_=Depends(current_user)):
    return {"crops": {key: value[0] for key, value in CULTIVOS.items()}, "soils": SUELOS}


def _legacy_grant(grant) -> dict:
    admin = grant.role == "admin"
    return {"user_id": grant.user_id, "parcel_id": grant.parcel_id,
            "edit_parcel": admin, "edit_limits": admin, "link_sensors": admin}


@router.get("/parcels/{parcel_id}/access")
def get_access(parcel_id: int, session: Session = Depends(get_session), actor: User = Depends(current_user)):
    org.require_scope_admin(session, actor, "parcel", parcel_id)
    return [_legacy_grant(grant) for grant in session.exec(grant_query("parcel", parcel_id)) if grant.user_id]


@router.put("/parcels/{parcel_id}/access/{user_id}")
def set_access(parcel_id: int, user_id: int, body: GrantIn,
               session: Session = Depends(get_session), actor: User = Depends(current_user)):
    org.lock_permissions(session, actor)
    org.require_scope_admin(session, actor, "parcel", parcel_id)
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(404, "Cuenta no encontrada")
    role = org.legacy_role(user, any(body.model_dump().values()))
    grant = org.save_grant(session, actor, "parcel", parcel_id, role, user_id=user_id)
    result = _legacy_grant(grant)
    session.commit()
    return result


@router.delete("/parcels/{parcel_id}/access/{user_id}", status_code=204)
def remove_access(parcel_id: int, user_id: int, session: Session = Depends(get_session),
                  actor: User = Depends(current_user)):
    org.lock_permissions(session, actor)
    org.require_scope_admin(session, actor, "parcel", parcel_id)
    grant = session.exec(grant_query("parcel", parcel_id).where(AccessGrant.user_id == user_id)).first()
    if grant:
        org.remove_grant(session, grant)
    session.commit()


@router.get("/parcels/{parcel_id}/limits")
def get_limits(parcel_id: int, session: Session = Depends(get_session), user: User = Depends(current_user)):
    require_parcel(session, user, parcel_id)
    return list(session.exec(select(ParcelLimit).where(ParcelLimit.parcel_id == parcel_id)))


@router.put("/parcels/{parcel_id}/limits/{sensor_type}")
def set_limits(parcel_id: int, sensor_type: str, body: LimitsIn,
               session: Session = Depends(get_session), user: User = Depends(current_user)):
    org.lock_permissions(session, user)
    require_parcel(session, user, parcel_id, "edit_limits")
    settings = body.model_dump()
    limits.validate(settings)
    group = session.get(ParcelLimit, (parcel_id, sensor_type))
    if group is None:
        group = ParcelLimit(parcel_id=parcel_id, sensor_type=sensor_type)
    group.sqlmodel_update(settings)
    session.add(group)
    session.exec(update(Sensor).where(
        Sensor.parcel_id == parcel_id, Sensor.type == sensor_type, Sensor.limit_override.is_(False),
    ).values(**settings))
    commit_unique(session, "Los límites cambiaron. Actualiza e inténtalo de nuevo")
    return group


@router.put("/sensors/{sensor_id}/limit")
def set_override(sensor_id: str, body: OverrideIn,
                 session: Session = Depends(get_session), user: User = Depends(current_user)):
    org.lock_permissions(session, user)
    sensor = session.get(Sensor, sensor_id)
    if sensor is None:
        raise HTTPException(404, "Sensor no encontrado")
    require_parcel(session, user, sensor.parcel_id, "edit_limits")
    settings = body.model_dump(exclude={"enabled"}) if body.enabled else limits.values(
        session.get(ParcelLimit, (sensor.parcel_id, sensor.type))
    )
    limits.validate(settings)
    sensor.limit_override = body.enabled
    limits.apply(sensor, settings)
    session.commit()
    return {"enabled": body.enabled, **settings}


@router.post("/device-codes", status_code=201)
def provision_device(body: ProvisionIn, session: Session = Depends(get_session), _=Depends(admin_only)):
    if session.get(Sensor, body.sensor_id) is not None:
        raise HTTPException(409, "El sensor ya está vinculado")
    code, password = token_urlsafe(18), token_urlsafe(28)
    device = User(username=f"sensor:{body.sensor_id}", password_hash=hash_password(password), role="device")
    session.add(device)
    try:
        session.flush()
        session.add(SensorClaim(code_hash=sha256(code.encode()).hexdigest(), device_user_id=device.id,
                                **body.model_dump()))
        commit_unique(session, "Ese sensor ya tiene un código")
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(409, "Ese sensor ya tiene un código") from error
    return {"code": code, "device_username": device.username, "device_password": password}


@router.post("/parcels/{parcel_id}/sensors/claim", status_code=201)
def claim_sensor(parcel_id: int, body: ClaimIn, session: Session = Depends(get_session),
                 user: User = Depends(current_user)):
    org.lock_permissions(session, user)
    require_parcel(session, user, parcel_id, "link_sensors")
    digest = sha256(body.code.strip().encode()).hexdigest()
    now = utcnow()
    result = session.exec(update(SensorClaim).where(
        SensorClaim.code_hash == digest, SensorClaim.used_at.is_(None)
    ).values(used_at=now))
    if result.rowcount != 1:
        raise HTTPException(404, "El código no existe o ya se ha utilizado")
    claim = session.get(SensorClaim, digest)
    group = session.get(ParcelLimit, (parcel_id, claim.sensor_type))
    sensor = Sensor(id=claim.sensor_id, parcel_id=parcel_id, type=claim.sensor_type,
                    unit=claim.unit, limit_override=False, expected_seconds=claim.expected_seconds,
                    device_user_id=claim.device_user_id, linked_at=now, **limits.values(group))
    session.add(sensor)
    commit_unique(session, "El sensor ya está vinculado")
    return {"id": sensor.id}


@router.put("/push-devices")
def register_push(body: TokenIn, session: Session = Depends(get_session), user: User = Depends(current_user)):
    if user.role in ("device", "simulator"):
        raise HTTPException(403, "Esta cuenta no puede registrar teléfonos")
    device = session.get(PushDevice, body.token) or PushDevice(token=body.token, user_id=user.id)
    device.user_id = user.id
    session.add(device)
    commit_unique(session, "El teléfono ya se está registrando. Inténtalo de nuevo")
    return {"registered": True}


@router.delete("/push-devices", status_code=204)
def unregister_push(body: TokenIn, session: Session = Depends(get_session), user: User = Depends(current_user)):
    device = session.get(PushDevice, body.token)
    if device and device.user_id == user.id:
        session.delete(device)
        session.commit()


class ParcelImageIn(ApiInput):
    jpeg: str = Field(max_length=1_500_000)


@router.put("/parcels/{parcel_id}/photo")
def upload_photo(parcel_id: int, body: ParcelImageIn, session: Session = Depends(get_session),
                 user: User = Depends(current_user)):
    org.lock_permissions(session, user)
    require_parcel(session, user, parcel_id, "edit_parcel")
    if session.get(Parcel, parcel_id) is None:
        raise HTTPException(404, "Parcela no encontrada")
    try:
        jpeg = b64decode(body.jpeg, validate=True)
    except Base64Error as error:
        raise HTTPException(422, "La foto no es válida") from error
    if not jpeg.startswith(b"\xff\xd8\xff") or not jpeg.endswith(b"\xff\xd9"):
        raise HTTPException(422, "La foto debe ser JPEG")
    picture = session.get(ParcelImage, parcel_id) or ParcelImage(parcel_id=parcel_id)
    picture.jpeg = jpeg
    picture.revision = token_urlsafe(12)
    session.add(picture)
    commit_unique(session, "La foto cambió. Vuelve a intentarlo")
    return {"revision": picture.revision}


@router.get("/parcels/{parcel_id}/photo")
def get_photo(parcel_id: int, format: Literal["json", "image"] | None = None,
              session: Session = Depends(get_session), user=Depends(reader)):
    parcel = session.get(Parcel, parcel_id)
    if parcel is None:
        raise HTTPException(404, "Parcela no encontrada")
    require_parcel(session, user, parcel_id, demo=config.PUBLIC_READ)
    picture = session.get(ParcelImage, parcel_id)
    if picture is not None and format != "image":
        return {"jpeg": b64encode(picture.jpeg).decode("ascii")}
    stored = (picture.jpeg, "image/jpeg") if picture is not None else fotos.leer(parcel_id)
    propia = stored is not None   # foto subida por la finca (no la de archivo de su cultivo)
    if stored is None:
        stock = fotos.leer_cultivo(parcel.crop)
        stored = (stock, "image/jpeg") if stock else (fotos.ilustracion(parcel.crop, parcel.name), "image/svg+xml")
    return Response(stored[0], media_type=stored[1],
                    headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
                             "X-Foto-Propia": "1" if propia else "0", "Access-Control-Expose-Headers": "X-Foto-Propia"})

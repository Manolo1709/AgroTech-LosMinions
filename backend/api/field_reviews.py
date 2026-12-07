"""Revisiones de campo sincronizadas y comprobaciones de riego."""

from base64 import b64decode
from binascii import Error as Base64Error
from datetime import datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import Field
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from backend import field_insights, services
from backend.access import require_parcel
from backend.api.deps import current_user
from backend.db import get_session
from backend.models import Alert, IncidentReview, ParcelEvent, Sensor, User, utcnow
from backend.organization import lock_permissions
from backend.schemas import ApiInput

router = APIRouter(prefix="/api", tags=["revisiones"])


class ReviewIn(ApiInput):
    note: str = Field("", max_length=500)
    photo: str | None = Field(None, max_length=160_000)
    reviewed_at: datetime


def _authorize(session, user, alert_id, permission=None):
    if user.role not in {"admin", "tecnico", "agricultor"}:
        raise HTTPException(403, "Usa una cuenta personal de Tilth")
    alert = session.get(Alert, alert_id)
    sensor = session.get(Sensor, alert.sensor_id) if alert else None
    if sensor is None:
        raise HTTPException(404, "Aviso no disponible")
    require_parcel(session, user, sensor.parcel_id, permission)


def _out(item):
    return dict(id=item.id, author=item.author, note=item.note, reviewed_at=services.iso(item.reviewed_at),
                has_photo=item.photo is not None)


@router.get("/alerts/{alert_id}/reviews")
def reviews(alert_id: int, session: Session = Depends(get_session), user: User = Depends(current_user)):
    _authorize(session, user, alert_id)
    rows = session.exec(select(IncidentReview).where(IncidentReview.alert_id == alert_id)
                        .order_by(col(IncidentReview.reviewed_at).desc()).limit(30)).all()
    return [_out(item) for item in rows]


@router.put("/alerts/{alert_id}/reviews/{review_id}")
def save_review(alert_id: int, review_id: UUID, body: ReviewIn,
                session: Session = Depends(get_session), user: User = Depends(current_user)):
    lock_permissions(session, user)
    _authorize(session, user, alert_id, "review")
    key = str(review_id)

    def checked(item):
        if item.alert_id != alert_id or item.user_id != user.id:
            raise HTTPException(409, "La revisión ya está asignada")
        return _out(item)

    existing = session.get(IncidentReview, key)
    if existing is not None:
        return checked(existing)
    stamp = services.to_utc(body.reviewed_at)
    if stamp > utcnow() + timedelta(minutes=5):
        raise HTTPException(422, "Revisa la fecha y hora del móvil")
    photo = None
    if body.photo:
        try:
            photo = b64decode(body.photo, validate=True)
        except Base64Error as error:
            raise HTTPException(422, "La foto no es válida") from error
        if not photo.startswith(b"\xff\xd8\xff") or not photo.endswith(b"\xff\xd9"):
            raise HTTPException(422, "La foto debe estar en formato JPEG")
    item = IncidentReview(id=key, alert_id=alert_id, user_id=user.id, author=user.username,
                          note=body.note.strip(), photo=photo, reviewed_at=stamp)
    session.add(item)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        existing = session.get(IncidentReview, key)
        if existing is not None:
            return checked(existing)
        raise
    return _out(item)


@router.get("/alerts/{alert_id}/reviews/{review_id}/photo")
def review_photo(alert_id: int, review_id: UUID,
                 session: Session = Depends(get_session), user: User = Depends(current_user)):
    _authorize(session, user, alert_id)
    item = session.get(IncidentReview, str(review_id))
    if item is None or item.alert_id != alert_id or item.photo is None:
        raise HTTPException(404, "No hay foto para esta revisión")
    return Response(item.photo, media_type="image/jpeg")


@router.get("/parcels/{parcel_id}/watering-response/{event_id}")
def watering_response(parcel_id: int, event_id: int,
                      session: Session = Depends(get_session), user: User = Depends(current_user)):
    require_parcel(session, user, parcel_id)
    event = session.get(ParcelEvent, event_id)
    if event is None or event.parcel_id != parcel_id or event.kind != "riego":
        raise HTTPException(404, "Riego no disponible")
    return field_insights.watering_response(session, event)
